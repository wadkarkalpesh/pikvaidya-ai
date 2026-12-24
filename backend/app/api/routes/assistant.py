"""
PikVaidya AI — Agricultural RAG Conversational Assistant Routes
==============================================================
Provides endpoints for interactive farmer Q&A grounded in verified ICAR/CIBRC knowledge:
1. POST   /api/v1/assistant/chat                  - Multi-turn conversational chat
2. POST   /api/v1/assistant/query                 - Direct stateless RAG query
3. POST   /api/v1/assistant/multimodal-chat       - Unified 7-tool multimodal orchestrator
4. POST   /api/v1/assistant/chat-stream           - Real incremental SSE streaming
5. GET    /api/v1/assistant/threads               - List persistent conversation threads
6. GET    /api/v1/assistant/threads/{session_id}  - Get thread + ordered messages
7. DELETE /api/v1/assistant/threads/{session_id}  - Delete thread
8. GET    /api/v1/assistant/memory                - Read consent-gated FarmerMemory
9. PUT    /api/v1/assistant/memory                - Update/correct/clear FarmerMemory & consent
10. DELETE /api/v1/assistant/memory               - Delete FarmerMemory record
11. GET   /api/v1/assistant/chunks                - Catalog of indexed knowledge chunks
"""

import json
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.rate_limit import chat_rate_limiter
from app.dependencies import get_db, get_optional_current_user
from app.models.conversation import ConversationMessage, ConversationThread, FarmerMemory
from app.models.diagnosis import Diagnosis
from app.models.farm import Farm
from app.models.user import User
from app.services.rag.assistant import MEMORY_LIST_FIELDS, MEMORY_TEXT_FIELDS, rag_assistant
from app.services.rag.indexer import rag_indexer
from app.services.rag.orchestrator import llm_orchestrator
from app.schemas.assistant import (
    ChatQueryRequest,
    ChatQueryResponse,
    ConversationMessageSchema,
    ConversationThreadDetailSchema,
    ConversationThreadRenameRequest,
    ConversationThreadSummarySchema,
    FarmerMemoryResponse,
    FarmerMemoryUpdateRequest,
    KnowledgeChunkResponse,
    MultimodalChatRequest,
    MultimodalChatResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["Agricultural RAG Assistant"])


def _enforce_context_ownership(
    db: Session,
    current_user: Optional[User],
    farm_id: Optional[int],
    diagnosis_id: Optional[int],
) -> None:
    """Prevents cross-user leakage of private farm_id or diagnosis_id context."""
    if farm_id is not None:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to bind farm_id context.",
            )
        farm = db.query(Farm).filter(Farm.id == farm_id).first()
        if not farm:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Farm not found.",
            )
        if farm.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this farm.",
            )

    if diagnosis_id is not None:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to bind diagnosis_id context.",
            )
        diag = db.query(Diagnosis).filter(Diagnosis.id == diagnosis_id).first()
        if not diag:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Diagnosis not found.",
            )
        if diag.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this diagnosis.",
            )


def _verify_thread_access(
    thread: ConversationThread,
    current_user: Optional[User],
    effective_key: Optional[str],
) -> None:
    """Enforces owner or client_session_key authorization for conversation threads."""
    if thread.user_id is not None:
        if current_user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to access this conversation thread.",
            )
        if thread.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this conversation thread.",
            )
        return

    if thread.client_session_key:
        if not effective_key or effective_key != thread.client_session_key:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Valid client_key is required to access this thread.",
            )
    elif current_user is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this thread.",
        )


@router.post(
    "/chat",
    response_model=ChatQueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Interactive Multilingual Agricultural Chat (Multi-turn RAG)",
    description=(
        "Answers farmer questions in Marathi (मराठी), Hindi (हिंदी), or English. "
        "Strictly grounded in verified ICAR/CIBRC agricultural packages with zero hallucination."
    ),
)
async def chat_with_assistant(
    request: ChatQueryRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> ChatQueryResponse:
    """Processes interactive farmer query with conversational memory and RAG grounding."""
    _enforce_context_ownership(db, current_user, request.farm_id, request.diagnosis_id)
    try:
        res = await rag_assistant.chat(
            message=request.message or "",
            session_id=request.session_id,
            crop=request.crop,
            diagnosis_id=request.diagnosis_id,
            farm_id=request.farm_id,
            preferred_language=request.preferred_language or request.language,
            diagnostic_context=request.diagnostic_context,
            weather_context=request.weather_context,
            db=db,
            current_user=current_user,
            client_session_key=request.client_session_key,
            persist_to_db=True,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return ChatQueryResponse(**res)


@router.post(
    "/query",
    response_model=ChatQueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Direct Stateless Agronomic Query",
    description="Stateless single-turn query against the agricultural RAG index.",
)
async def query_assistant(
    request: ChatQueryRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> ChatQueryResponse:
    """Executes single-turn RAG retrieval and response synthesis."""
    _enforce_context_ownership(db, current_user, request.farm_id, request.diagnosis_id)
    res = await rag_assistant.chat(
        message=request.message or "",
        session_id=None,
        crop=request.crop,
        diagnosis_id=request.diagnosis_id,
        farm_id=request.farm_id,
        preferred_language=request.preferred_language or request.language,
        diagnostic_context=request.diagnostic_context,
        weather_context=request.weather_context,
        db=db,
        current_user=current_user,
        persist_to_db=False,
    )
    return ChatQueryResponse(**res)


@router.post(
    "/multimodal-chat",
    response_model=MultimodalChatResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(chat_rate_limiter.check)],
    summary="Multimodal Conversational AI & Multi-Tool Agent Orchestrator",
    description=(
        "Processes multimodal farmer inputs (Text, Image, PDF, Voice) through the 7-tool Orchestrator, "
        "dispatching Vision Screening, Weather Risk, Soil Intelligence, RAG + A-K Prescriptions, "
        "Yield Estimation, Farm Economics, and KVK Referral with persistent threads and consent-gated memory."
    ),
)
async def multimodal_chat(
    request: MultimodalChatRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> MultimodalChatResponse:
    """Dispatches multimodal input to specialized tools and synthesizes grounded agent response."""
    _enforce_context_ownership(db, current_user, request.farm_id, request.diagnosis_id)
    try:
        return await llm_orchestrator.orchestrate(
            request=request,
            db=db,
            current_user=current_user,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.post(
    "/chat-stream",
    dependencies=[Depends(chat_rate_limiter.check)],
    summary="Incremental Real-Time Streaming Response (Server-Sent Events)",
    description="Streams tool execution traces as each tool completes, markdown-preserving tokens, and full done payload.",
)
async def chat_stream(
    request: MultimodalChatRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Streams real incremental tool, token, and done events via SSE."""
    _enforce_context_ownership(db, current_user, request.farm_id, request.diagnosis_id)
    if request.session_id:
        try:
            rag_assistant.get_or_create_session(
                session_id=request.session_id,
                db=db,
                user_id=current_user.id if current_user else None,
                client_session_key=request.client_session_key,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    async def event_generator():
        try:
            async for event_name, payload in llm_orchestrator.orchestrate_stream(
                request=request,
                db=db,
                current_user=current_user,
            ):
                yield f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"
        except Exception as exc:
            logger.error("Chat stream error: %s", exc)
            yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/threads",
    response_model=List[ConversationThreadSummarySchema],
    status_code=status.HTTP_200_OK,
    summary="List Persistent Conversation Threads",
)
def list_conversation_threads(
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    q_search: Optional[str] = Query(None, alias="q", max_length=120, description="Optional search query"),
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> List[ConversationThreadSummarySchema]:
    """Lists conversation threads owned by the authenticated user or anonymous client_key."""
    eff_key = client_key or client_session_key
    if current_user is None and not eff_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication or client_key is required to list conversation threads.",
        )

    q = db.query(ConversationThread)
    if current_user is not None:
        q = q.filter(ConversationThread.user_id == current_user.id)
    else:
        q = q.filter(
            ConversationThread.client_session_key == eff_key,
            ConversationThread.user_id.is_(None),
        )

    if q_search and q_search.strip():
        term = f"%{q_search.strip()}%"
        q = q.filter(
            (ConversationThread.title.ilike(term)) | (ConversationThread.active_crop.ilike(term))
        )

    threads = (
        q.order_by(ConversationThread.updated_at.desc(), ConversationThread.id.desc())
        .limit(limit)
        .all()
    )
    if not threads:
        return []

    thread_ids = [t.id for t in threads]
    counts = dict(
        db.query(ConversationMessage.thread_id, func.count(ConversationMessage.id))
        .filter(ConversationMessage.thread_id.in_(thread_ids))
        .group_by(ConversationMessage.thread_id)
        .all()
    )

    return [
        ConversationThreadSummarySchema(
            id=t.id,
            session_id=t.session_id,
            title=t.title,
            language=t.language,
            active_crop=t.active_crop,
            active_disease=t.active_disease,
            active_farm_id=t.active_farm_id,
            message_count=int(counts.get(t.id, 0)),
            created_at=t.created_at,
            updated_at=t.updated_at,
        )
        for t in threads
    ]


@router.get(
    "/threads/{session_id}",
    response_model=ConversationThreadDetailSchema,
    status_code=status.HTTP_200_OK,
    summary="Get Conversation Thread & Ordered Messages",
)
def get_conversation_thread(
    session_id: str,
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> ConversationThreadDetailSchema:
    """Returns a conversation thread with ordered messages after verifying ownership."""
    thread = (
        db.query(ConversationThread)
        .filter(ConversationThread.session_id == session_id)
        .first()
    )
    if not thread:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation thread not found.",
        )

    _verify_thread_access(thread, current_user, client_key or client_session_key)

    messages = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.thread_id == thread.id)
        .order_by(ConversationMessage.id.asc())
        .all()
    )
    return ConversationThreadDetailSchema(
        id=thread.id,
        session_id=thread.session_id,
        title=thread.title,
        language=thread.language,
        active_crop=thread.active_crop,
        active_disease=thread.active_disease,
        active_farm_id=thread.active_farm_id,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=[ConversationMessageSchema.model_validate(m) for m in messages],
    )


@router.patch(
    "/threads/{session_id}",
    response_model=ConversationThreadSummarySchema,
    summary="Rename Conversation Thread",
)
def rename_conversation_thread(
    session_id: str,
    payload: ConversationThreadRenameRequest,
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Renames a conversation thread after verifying ownership."""
    thread = (
        db.query(ConversationThread)
        .filter(ConversationThread.session_id == session_id)
        .first()
    )
    if not thread:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation thread not found.",
        )

    _verify_thread_access(
        thread,
        current_user,
        client_key or client_session_key or payload.client_key or payload.client_session_key,
    )
    cleaned_title = payload.title.strip()
    if not cleaned_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Conversation title cannot be empty.",
        )
    thread.title = cleaned_title[:120]
    db.add(thread)
    db.commit()
    db.refresh(thread)
    msg_count = (
        db.query(func.count(ConversationMessage.id))
        .filter(ConversationMessage.thread_id == thread.id)
        .scalar()
        or 0
    )
    return ConversationThreadSummarySchema(
        id=thread.id,
        session_id=thread.session_id,
        title=thread.title,
        language=thread.language,
        active_crop=thread.active_crop,
        active_disease=thread.active_disease,
        active_farm_id=thread.active_farm_id,
        message_count=int(msg_count),
        created_at=thread.created_at,
        updated_at=thread.updated_at,
    )


@router.delete(
    "/threads/{session_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete Conversation Thread",
)
def delete_conversation_thread(
    session_id: str,
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Deletes a conversation thread and its messages after verifying ownership."""
    thread = (
        db.query(ConversationThread)
        .filter(ConversationThread.session_id == session_id)
        .first()
    )
    if not thread:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation thread not found.",
        )

    _verify_thread_access(thread, current_user, client_key or client_session_key)
    db.delete(thread)
    db.commit()
    rag_assistant.sessions.pop(session_id, None)
    return {"deleted": True, "session_id": session_id}


@router.get(
    "/memory",
    response_model=FarmerMemoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Read Consent-Gated Farmer Memory",
)
def get_farmer_memory(
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> FarmerMemoryResponse:
    """Returns stored longitudinal FarmerMemory for the authenticated user or client_key."""
    eff_key = client_key or client_session_key
    if current_user is None and not eff_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication or client_key is required to access farmer memory.",
        )

    mem = rag_assistant.load_farmer_memory(
        db=db,
        user_id=current_user.id if current_user else None,
        client_session_key=eff_key,
    )
    if mem is None:
        return FarmerMemoryResponse(
            user_id=current_user.id if current_user else None,
            client_session_key=eff_key if current_user is None else None,
            consent_granted=True,
        )
    return FarmerMemoryResponse.model_validate(mem)


@router.put(
    "/memory",
    response_model=FarmerMemoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Update, Correct, or Clear Farmer Memory & Consent",
)
def update_farmer_memory(
    payload: FarmerMemoryUpdateRequest,
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> FarmerMemoryResponse:
    """Allows the farmer to inspect, correct, toggle consent, or wipe stored memory."""
    eff_key = client_key or client_session_key or payload.client_session_key
    if current_user is None and not eff_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication or client_key is required to update farmer memory.",
        )

    mem = rag_assistant.get_or_create_farmer_memory(
        db=db,
        user_id=current_user.id if current_user else None,
        client_session_key=eff_key,
    )
    if mem is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not initialize farmer memory record.",
        )

    if payload.clear_memory:
        for f_key in MEMORY_TEXT_FIELDS:
            setattr(mem, f_key, None)
        for l_key in MEMORY_LIST_FIELDS:
            setattr(mem, l_key, None)
        mem.farm_size_acres = None

    if payload.consent_granted is not None:
        mem.consent_granted = payload.consent_granted

    # Build a dict of all canonical fields that have values (including alias-mapped ones)
    _alias_exclude = {"clear_memory", "client_session_key", "farmer_name", "mobile",
                      "primary_crop", "memory_consent", "location_consent", "irrigation"}
    canonical_updates = {
        k: v for k, v in payload.model_dump(exclude_none=True).items()
        if k not in _alias_exclude and k != "consent_granted"
    }

    if "farm_size_acres" in canonical_updates:
        mem.farm_size_acres = canonical_updates.pop("farm_size_acres")
    else:
        canonical_updates.pop("farm_size_acres", None)

    for f_key in MEMORY_TEXT_FIELDS:
        if f_key in canonical_updates:
            setattr(mem, f_key, canonical_updates[f_key])
    for l_key in MEMORY_LIST_FIELDS:
        if l_key in canonical_updates:
            setattr(mem, l_key, canonical_updates[l_key])

    db.add(mem)
    db.commit()
    db.refresh(mem)
    return FarmerMemoryResponse.model_validate(mem)


@router.delete(
    "/memory",
    status_code=status.HTTP_200_OK,
    summary="Delete Farmer Memory Record",
)
def delete_farmer_memory(
    client_key: Optional[str] = Query(None, description="Anonymous client session key"),
    client_session_key: Optional[str] = Query(None, description="Alias for client_key"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Deletes stored FarmerMemory for the authenticated user or anonymous client_key."""
    eff_key = client_key or client_session_key
    if current_user is None and not eff_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication or client_key is required to delete farmer memory.",
        )

    mem = rag_assistant.load_farmer_memory(
        db=db,
        user_id=current_user.id if current_user else None,
        client_session_key=eff_key,
    )
    if mem is not None:
        db.delete(mem)
        db.commit()
    return {"deleted": True}


@router.get(
    "/chunks",
    response_model=List[KnowledgeChunkResponse],
    status_code=status.HTTP_200_OK,
    summary="List Indexed Knowledge Chunks",
    description="Inspect indexed agricultural documents, sections, and language translations.",
)
def list_knowledge_chunks(
    crop: Optional[str] = Query(None, description="Filter by crop (e.g. sugarcane)"),
    lang: Optional[str] = Query(None, description="Filter by language ('en', 'mr', 'hi')"),
    limit: int = Query(50, ge=1, le=200, description="Max chunks to return"),
) -> List[KnowledgeChunkResponse]:
    """Returns catalog of indexed pathology knowledge chunks."""
    if not rag_indexer.is_indexed:
        rag_indexer.build_index_from_seeds()

    results = []
    for c in rag_indexer.chunks:
        if crop and c.crop.lower() != crop.lower():
            continue
        if lang and c.language.lower() != lang.lower():
            continue

        results.append(
            KnowledgeChunkResponse(
                chunk_id=c.chunk_id,
                disease_id=c.disease_id,
                crop=c.crop,
                disease_name=c.disease_name,
                scientific_name=c.scientific_name,
                section=c.section,
                language=c.language,
                snippet=c.text[:200] + ("..." if len(c.text) > 200 else ""),
                metadata=c.metadata,
            )
        )
        if len(results) >= limit:
            break

    return results
