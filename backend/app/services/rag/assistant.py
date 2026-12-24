"""
PikVaidya AI — Agricultural RAG Conversational Assistant
========================================================
Orchestrates multi-turn dialogue, language auto-detection (Marathi, Hindi, English),
DB-backed session & consent-gated farmer memory, query contextualization, and
fact-grounded response generation.
"""

import re
import uuid
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.services.rag.indexer import rag_indexer
from app.services.rag.grounding import AgriculturalGroundingEngine
from app.services.weather_service import weather_service
from app.models.conversation import ConversationMessage, ConversationThread, FarmerMemory
from app.models.diagnosis import Diagnosis
from app.models.farm import Farm
from app.models.user import User

logger = logging.getLogger(__name__)

_UNSET = object()

MEMORY_TEXT_FIELDS = (
    "farmer_location",
    "district",
    "active_crop",
    "crop_variety",
    "sowing_date",
    "growth_stage",
    "soil_type",
    "irrigation_system",
    "water_availability",
    "budget_constraints",
    "farming_preferences",
)
MEMORY_LIST_FIELDS = (
    "fertilizer_history",
    "pesticide_history",
    "previous_disease_observations",
)


@dataclass
class ChatMessage:
    role: str  # "user" or "assistant"
    content: str
    language: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ChatSession:
    session_id: str
    history: List[ChatMessage] = field(default_factory=list)
    active_crop: Optional[str] = None
    active_disease: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    district: Optional[str] = None
    farm_id: Optional[int] = None
    language: str = "en"
    user_id: Optional[int] = None
    client_session_key: Optional[str] = None


class AgriculturalRAGAssistant:
    """Manages conversational agricultural advisory sessions with DB persistence and hybrid RAG retrieval."""

    def __init__(self):
        self.sessions: Dict[str, ChatSession] = {}
        # Distinct Marathi linguistic markers (Devanagari)
        self.MR_KEYWORDS = {
            "ऊस", "उसावर", "उसावरील", "आहे", "आहेत", "करावे", "करावी", "नाही",
            "पाने", "पानांवर", "औषध", "फवारणी", "काय", "कोणती", "कशी", "सांगा",
            "पडलेल्या", "कूज", "तांबेरा", "माझे", "तुम्ही", "कांदा", "टोमॅटो", "खत",
            "लागवड", "किती", "टाकू", "टाकावे", "द्यावे", "कापणी", "अंतर", "पेरणी",
        }
        # Distinct Hindi linguistic markers (Devanagari)
        self.HI_KEYWORDS = {
            "गन्ना", "गन्ने", "है", "हैं", "करें", "नहीं", "पत्तियां", "पत्ती",
            "दवा", "छिड़काव", "रोकथाम", "कैसे", "उपाय", "में", "बताएं", "होता",
            "होती", "लाल", "मेरी", "मेरा", "प्याज", "टमाटर", "खाद",
            "बुवाई", "कितनी", "कितना", "डालें", "सिंचाई", "कटाई", "दूरी", "चाहिए",
        }
        # Romanized / Transliterated Marathi markers
        self.ROMAN_MR_KEYWORDS = {
            "usa", "usachi", "usavar", "usala", "madhe", "lagvad", "lagwad",
            "kiti", "taku", "takave", "takavi", "karavi", "karave", "karaychi",
            "ahe", "aahe", "aahet", "dyave", "dyavi", "favarni", "fawarni",
            "kanda", "kandyachi", "kandyala", "khat", "khate", "pani", "kadhi",
            "kapni", "kadhni", "antar", "perni", "biane", "biyani", "sanga",
            "kase", "kuthle", "aushadh", "karpa", "tambera", "sheta", "pik",
            "pane", "pivali", "padli", "mazyakade", "tumhi", "kujva",
        }
        # Strong Marathi-exclusive Romanized words (1 match is unambiguous)
        self.STRONG_ROMAN_MR = {
            "lagvad", "lagwad", "taku", "takave", "madhe", "aahe", "karave",
            "karavi", "dyave", "favarni", "fawarni", "usachi", "usavar",
            "kandyachi", "kadhni", "kapni", "biane", "sanga", "mazyakade",
        }
        # Romanized / Transliterated Hindi markers
        self.ROMAN_HI_KEYWORDS = {
            "ganne", "ganna", "buvai", "buwai", "kitni", "kitna", "kitne",
            "kare", "karni", "karna", "chahiye", "chahie", "hai", "hain",
            "pyaj", "pyaaz", "tamatar", "tamaatar", "khad", "khaad", "dava",
            "dawai", "chidkav", "chhidkav", "sinchai", "paani", "kab", "kaise",
            "kaun", "batao", "bataiye", "fasal", "patte", "patti", "peele",
            "kheti", "katai", "duri", "beej", "mitti", "mausam", "barish",
            "mein", "daale", "dale", "dalna", "dalen", "lagaye", "laga",
        }
        # Strong Hindi-exclusive Romanized words (1 match is unambiguous)
        self.STRONG_ROMAN_HI = {
            "ganne", "buvai", "buwai", "chahiye", "chahie", "chidkav",
            "chhidkav", "sinchai", "bataiye", "batao", "daale", "dalen",
            "kitni", "kitna", "pyaaz", "katai", "fasal", "kaise",
        }
        self.TRANSLIT_EXPANSIONS = {
            "usa": "sugarcane ऊस",
            "usachi": "sugarcane ऊस",
            "usavar": "sugarcane ऊस",
            "ganne": "sugarcane गन्ना",
            "ganna": "sugarcane गन्ना",
            "kanda": "onion कांदा",
            "kandyachi": "onion कांदा",
            "pyaj": "onion प्याज",
            "pyaaz": "onion प्याज",
            "tamatar": "tomato टमाटर",
            "soyabean": "soybean सोयाबीन",
            "soyabin": "soybean सोयाबीन",
            "lagvad": "planting sowing seed rate",
            "lagwad": "planting sowing seed rate",
            "buvai": "planting sowing seed rate",
            "buwai": "planting sowing seed rate",
            "perni": "sowing seed rate",
            "biane": "seed rate quantity",
            "beej": "seed rate quantity",
            "kiti": "how much quantity",
            "kitni": "how much quantity",
            "kitna": "how much quantity",
            "antar": "spacing distance",
            "duri": "spacing distance",
            "khat": "fertilizer nutrient",
            "khad": "fertilizer nutrient",
            "khaad": "fertilizer nutrient",
            "pani": "irrigation water",
            "paani": "irrigation water",
            "sinchai": "irrigation water",
            "kapni": "harvest maturity",
            "katai": "harvest maturity",
            "kadhni": "harvest maturity",
            "karpa": "blight disease",
            "tambera": "rust disease",
            "favarni": "spray pesticide",
            "chidkav": "spray pesticide",
            "aushadh": "medicine treatment",
            "dawai": "medicine treatment",
            "mausam": "weather rain",
            "barish": "rain weather",
            "mitti": "soil",
        }
        self.FOLLOWUP_MARKERS = {
            "this", "that", "it", "its", "same", "above", "dosage", "dose", "spray",
            "spraying", "chemical", "medicine", "fertilizer", "cost", "profit",
            "yield", "harvest", "schedule", "alternative", "instead", "already",
            "control", "treatment", "prevent", "how much", "when", "why", "which",
            "यावर", "त्यावर", "याची", "त्याची", "औषध", "फवारणी", "किती", "कसे",
            "खत", "उत्पन्न", "नफा", "खर्च", "पर्याय", "आधीच",
            "इसपर", "उसपर", "इसकी", "दवा", "छिड़काव", "मात्रा", "कितना", "कैसे",
            "खाद", "उपज", "लागत", "मुनाफा", "पहले ही",
        }

    def detect_language(self, text: str, fallback_lang: str = "en") -> str:
        """Detects Marathi, Hindi, or English — including Romanized/transliterated Marathi and Hindi."""
        raw = text or ""
        devanagari_chars = len(re.findall(r"[\u0900-\u097F]", raw))
        words = set(re.findall(r"[\w\u0900-\u097F]+", raw.lower()))
        if devanagari_chars > 3:
            mr_count = len(words & self.MR_KEYWORDS)
            hi_count = len(words & self.HI_KEYWORDS)
            if hi_count > mr_count:
                return "hi"
            if mr_count > hi_count:
                return "mr"
            if "ळ" in raw:
                return "mr"
            return fallback_lang if fallback_lang in ["mr", "hi"] else "mr"

        # Romanized / Transliterated Marathi vs Hindi detection
        mr_roman = len(words & self.ROMAN_MR_KEYWORDS)
        hi_roman = len(words & self.ROMAN_HI_KEYWORDS)
        mr_strong = len(words & self.STRONG_ROMAN_MR)
        hi_strong = len(words & self.STRONG_ROMAN_HI)

        if (mr_roman >= 2 or mr_strong >= 1) and (mr_roman + mr_strong * 2) > (hi_roman + hi_strong * 2):
            return "mr"
        if (hi_roman >= 2 or hi_strong >= 1) and (hi_roman + hi_strong * 2) >= (mr_roman + mr_strong * 2):
            return "hi"
        if mr_roman >= 2:
            return "mr"

        fb = (fallback_lang or "en").lower()
        return fb if fb in ["en", "mr", "hi"] else "en"

    def normalize_query_for_rag(self, text: str) -> str:
        """Expands Romanized Marathi/Hindi farming terms into canonical terms for RAG/intent matching."""
        if not text:
            return ""
        tokens = re.findall(r"[\w\u0900-\u097F]+", text.lower())
        extras: List[str] = []
        for tok in tokens:
            if tok in self.TRANSLIT_EXPANSIONS:
                extras.append(self.TRANSLIT_EXPANSIONS[tok])
        return f"{text} {' '.join(extras)}".strip() if extras else text

    def get_or_create_session(
        self,
        session_id: Optional[str] = None,
        db: Optional[Session] = None,
        user_id: Optional[int] = None,
        client_session_key: Optional[str] = None,
    ) -> ChatSession:
        """Retrieves existing session (hydrating from DB if present) or creates a new one."""
        sid = session_id.strip() if session_id and session_id.strip() else str(uuid.uuid4())

        if db is not None:
            try:
                thread = (
                    db.query(ConversationThread)
                    .filter(ConversationThread.session_id == sid)
                    .first()
                )
                if thread is not None:
                    if thread.user_id is not None:
                        if user_id is None or thread.user_id != user_id:
                            raise PermissionError("Not authorized to access this conversation thread.")
                    elif (
                        thread.client_session_key
                        and client_session_key
                        and thread.client_session_key != client_session_key
                    ):
                        raise PermissionError("Not authorized to access this conversation thread.")

                    msgs = (
                        db.query(ConversationMessage)
                        .filter(ConversationMessage.thread_id == thread.id)
                        .order_by(ConversationMessage.id.asc())
                        .all()
                    )[-20:]
                    session = ChatSession(
                        session_id=thread.session_id,
                        history=[
                            ChatMessage(
                                role=m.role,
                                content=m.content,
                                language=m.language,
                                metadata=m.structured_data_json or {},
                            )
                            for m in msgs
                        ],
                        active_crop=thread.active_crop,
                        active_disease=thread.active_disease,
                        farm_id=thread.active_farm_id,
                        language=thread.language or "en",
                        user_id=thread.user_id,
                        client_session_key=thread.client_session_key,
                    )
                    self.sessions[sid] = session
                    return session
            except PermissionError:
                raise
            except SQLAlchemyError as err:
                logger.warning("DB session hydration fallback to memory: %s", err)
                try:
                    db.rollback()
                except Exception:
                    pass

        if sid not in self.sessions:
            self.sessions[sid] = ChatSession(
                session_id=sid,
                user_id=user_id,
                client_session_key=client_session_key,
            )
        else:
            existing = self.sessions[sid]
            if user_id is not None and existing.user_id is None:
                existing.user_id = user_id
            if client_session_key and existing.client_session_key is None:
                existing.client_session_key = client_session_key
        return self.sessions[sid]

    def load_farmer_memory(
        self,
        db: Optional[Session],
        user_id: Optional[int] = None,
        client_session_key: Optional[str] = None,
    ) -> Optional[FarmerMemory]:
        """Loads persisted FarmerMemory by authenticated user_id or anonymous client_session_key."""
        if db is None:
            return None
        try:
            if user_id is not None:
                return db.query(FarmerMemory).filter(FarmerMemory.user_id == user_id).first()
            if client_session_key:
                return (
                    db.query(FarmerMemory)
                    .filter(
                        FarmerMemory.client_session_key == client_session_key,
                        FarmerMemory.user_id.is_(None),
                    )
                    .first()
                )
        except SQLAlchemyError as err:
            logger.warning("Could not load FarmerMemory: %s", err)
            try:
                db.rollback()
            except Exception:
                pass
        return None

    def get_or_create_farmer_memory(
        self,
        db: Optional[Session],
        user_id: Optional[int] = None,
        client_session_key: Optional[str] = None,
    ) -> Optional[FarmerMemory]:
        """Retrieves or initializes a FarmerMemory row for user_id or client_session_key."""
        if db is None or (user_id is None and not client_session_key):
            return None
        mem = self.load_farmer_memory(db, user_id=user_id, client_session_key=client_session_key)
        if mem is not None:
            return mem
        try:
            mem = FarmerMemory(
                user_id=user_id,
                client_session_key=client_session_key if user_id is None else None,
                consent_granted=True,
            )
            db.add(mem)
            db.commit()
            db.refresh(mem)
            return mem
        except SQLAlchemyError as err:
            logger.warning("Could not create FarmerMemory: %s", err)
            try:
                db.rollback()
            except Exception:
                pass
            return None

    @staticmethod
    def farmer_memory_to_dict(mem: Optional[FarmerMemory]) -> Optional[Dict[str, Any]]:
        """Serializes FarmerMemory ORM model to a plain dictionary."""
        if mem is None:
            return None
        return {
            "id": mem.id,
            "user_id": mem.user_id,
            "client_session_key": mem.client_session_key,
            "consent_granted": bool(mem.consent_granted),
            "farmer_location": mem.farmer_location,
            "district": mem.district,
            "farm_size_acres": mem.farm_size_acres,
            "active_crop": mem.active_crop,
            "crop_variety": mem.crop_variety,
            "sowing_date": mem.sowing_date,
            "growth_stage": mem.growth_stage,
            "soil_type": mem.soil_type,
            "irrigation_system": mem.irrigation_system,
            "water_availability": mem.water_availability,
            "fertilizer_history": mem.fertilizer_history or [],
            "pesticide_history": mem.pesticide_history or [],
            "previous_disease_observations": mem.previous_disease_observations or [],
            "budget_constraints": mem.budget_constraints,
            "farming_preferences": mem.farming_preferences,
            "updated_at": mem.updated_at.isoformat() if mem.updated_at else None,
        }

    def update_farmer_memory(
        self,
        db: Optional[Session],
        user_id: Optional[int] = None,
        client_session_key: Optional[str] = None,
        updates: Optional[Dict[str, Any]] = None,
        save_memory: bool = True,
    ) -> Optional[FarmerMemory]:
        """Updates consent-gated FarmerMemory with newly extracted context."""
        if db is None or not save_memory or not updates:
            return self.load_farmer_memory(db, user_id=user_id, client_session_key=client_session_key)
        if user_id is None and not client_session_key:
            return None

        mem = self.get_or_create_farmer_memory(db, user_id=user_id, client_session_key=client_session_key)
        if mem is None or not mem.consent_granted:
            return mem

        changed = False
        for key in MEMORY_TEXT_FIELDS:
            val = updates.get(key)
            if val is not None and str(val).strip() != "":
                if getattr(mem, key) != val:
                    setattr(mem, key, val)
                    changed = True

        if updates.get("farm_size_acres") is not None:
            size_val = float(updates["farm_size_acres"])
            if size_val > 0 and mem.farm_size_acres != size_val:
                mem.farm_size_acres = size_val
                changed = True

        for list_key in MEMORY_LIST_FIELDS:
            new_items = updates.get(list_key)
            if not new_items:
                continue
            items_to_add = new_items if isinstance(new_items, list) else [new_items]
            existing = list(getattr(mem, list_key) or [])
            for item in items_to_add:
                item_str = str(item).strip()
                if item_str and item_str not in existing:
                    existing.append(item_str)
                    changed = True
            if len(existing) > 15:
                existing = existing[-15:]
            setattr(mem, list_key, existing)

        if changed:
            try:
                db.add(mem)
                db.commit()
                db.refresh(mem)
            except SQLAlchemyError as err:
                logger.warning("Could not persist FarmerMemory updates: %s", err)
                try:
                    db.rollback()
                except Exception:
                    pass
        return mem

    def persist_turn(
        self,
        db: Optional[Session],
        session: ChatSession,
        user_msg: str,
        assistant_msg: str,
        language: str,
        title_hint: Optional[str] = None,
        user_attachments: Optional[List[Dict[str, Any]]] = None,
        tools_json: Optional[List[Dict[str, Any]]] = None,
        sources_json: Optional[List[Dict[str, Any]]] = None,
        structured_data_json: Optional[Dict[str, Any]] = None,
        edit_message_id: Optional[int] = None,
    ) -> None:
        """Persists user + assistant turn to ConversationThread & ConversationMessage."""
        if db is None:
            return
        try:
            thread = (
                db.query(ConversationThread)
                .filter(ConversationThread.session_id == session.session_id)
                .first()
            )
            if thread is None:
                clean_title = (title_hint or user_msg or "Agricultural Consultation").strip()
                if len(clean_title) > 80:
                    clean_title = clean_title[:77] + "..."
                thread = ConversationThread(
                    session_id=session.session_id,
                    user_id=session.user_id,
                    client_session_key=session.client_session_key,
                    title=clean_title or "Agricultural Consultation",
                    language=language,
                    active_crop=session.active_crop,
                    active_disease=session.active_disease,
                    active_farm_id=session.farm_id,
                )
                db.add(thread)
                db.flush()
            else:
                if session.user_id is not None and thread.user_id is None:
                    thread.user_id = session.user_id
                if session.client_session_key and thread.client_session_key is None:
                    thread.client_session_key = session.client_session_key
                thread.language = language
                thread.active_crop = session.active_crop
                thread.active_disease = session.active_disease
                if session.farm_id is not None:
                    thread.active_farm_id = session.farm_id
                if not thread.title and (title_hint or user_msg):
                    raw_t = (title_hint or user_msg).strip()
                    thread.title = raw_t[:77] + "..." if len(raw_t) > 80 else raw_t

            if edit_message_id is not None:
                db.query(ConversationMessage).filter(
                    ConversationMessage.thread_id == thread.id,
                    ConversationMessage.id >= edit_message_id,
                ).delete(synchronize_session=False)

            u_row = ConversationMessage(
                thread_id=thread.id,
                role="user",
                content=user_msg,
                language=language,
                attachments_json=user_attachments,
            )
            a_row = ConversationMessage(
                thread_id=thread.id,
                role="assistant",
                content=assistant_msg,
                language=language,
                tools_json=tools_json,
                sources_json=sources_json,
                structured_data_json=structured_data_json,
            )
            db.add(u_row)
            db.add(a_row)
            db.commit()
        except SQLAlchemyError as err:
            logger.warning("Could not persist conversation turn to DB: %s", err)
            try:
                db.rollback()
            except Exception:
                pass

    async def chat(
        self,
        message: str,
        session_id: Optional[str] = None,
        crop: Optional[str] = "sugarcane",
        diagnosis_id: Optional[int] = None,
        farm_id: Optional[int] = None,
        preferred_language: Optional[str] = None,
        diagnostic_context: Optional[Dict[str, Any]] = None,
        weather_context: Optional[Dict[str, Any]] = None,
        db: Optional[Session] = None,
        current_user: Any = _UNSET,
        client_session_key: Optional[str] = None,
        persist_to_db: bool = True,
    ) -> Dict[str, Any]:
        """Executes multi-turn conversational chat with RAG fact grounding and DB persistence."""
        auth_user: Optional[User] = None if current_user is _UNSET else current_user
        user_id = auth_user.id if auth_user is not None else None
        enforce_ownership = current_user is not _UNSET

        session = self.get_or_create_session(
            session_id=session_id if persist_to_db else None,
            db=db if persist_to_db else None,
            user_id=user_id,
            client_session_key=client_session_key,
        )

        if crop and crop.strip().lower() not in ("", "auto", "unknown"):
            session.active_crop = crop.lower().strip()
        elif not session.active_crop:
            session.active_crop = "sugarcane"

        memory_obj = self.load_farmer_memory(db, user_id=user_id, client_session_key=client_session_key)
        memory_dict = self.farmer_memory_to_dict(memory_obj)

        # 1. Detect language
        detected_lang = self.detect_language(message or "", fallback_lang=preferred_language or "en")
        session.language = detected_lang

        # 2. Contextualize query with multi-turn history & FarmerMemory
        search_query = self._expand_query_with_history(message or "", session, memory_dict=memory_dict)

        # 3. Resolve diagnostic context if diagnosis_id is provided or passed directly
        diag_context = diagnostic_context
        if diagnosis_id and db:
            diag = db.query(Diagnosis).filter(Diagnosis.id == diagnosis_id).first()
            if diag:
                if enforce_ownership and (auth_user is None or diag.user_id != auth_user.id):
                    diag = None
            if diag:
                diag_context = {
                    "crop": diag.crop_name.lower() if getattr(diag, "crop_name", None) else session.active_crop,
                    "disease_name": diag.disease_name_en,
                    "predicted_disease": diag.disease_name_en,
                    "confidence": diag.confidence or 0.85,
                    "severity": diag.severity.value if diag.severity else "MODERATE",
                }
                session.active_disease = diag.disease_name_en

        if diag_context and diag_context.get("predicted_disease"):
            session.active_disease = diag_context.get("predicted_disease")

        # 4. Resolve farm microclimate if farm_id is provided or passed directly
        w_context = weather_context
        if farm_id and db:
            farm = db.query(Farm).filter(Farm.id == farm_id).first()
            if farm and enforce_ownership and (auth_user is None or farm.user_id != auth_user.id):
                farm = None
            if farm and farm.latitude and farm.longitude:
                session.farm_id = farm.id
                session.latitude = farm.latitude
                session.longitude = farm.longitude
                try:
                    w_data = await weather_service.get_current_weather(farm.latitude, farm.longitude)
                    s_assess = weather_service.assess_spray_suitability(w_data)
                    w_context = {
                        "temperature_c": w_data.temperature_c,
                        "relative_humidity_pct": w_data.relative_humidity_pct,
                        "wind_speed_kmh": w_data.wind_speed_kmh,
                        "is_safe_to_spray": s_assess.is_safe_to_spray,
                    }
                except Exception as w_err:
                    logger.warning("Could not load weather context: %s", w_err)

        # 5. Hybrid RAG Search with Cross-Score Context Reranking
        retrieval_results = rag_indexer.search(
            query=search_query,
            crop_filter=session.active_crop,
            language_filter=detected_lang,
            diagnostic_context=diag_context,
            weather_context=w_context,
            top_k=4,
        )

        # 6. Fact Grounding & Response Synthesis
        grounded_res = AgriculturalGroundingEngine.synthesize_response(
            query=message or "",
            retrieval_results=retrieval_results,
            language=detected_lang,
            diagnostic_context=diag_context,
            weather_context=w_context,
        )

        # 7. Update Session Memory & Persist Turn
        session.history.append(ChatMessage(role="user", content=message or "", language=detected_lang))
        session.history.append(ChatMessage(role="assistant", content=grounded_res.answer, language=detected_lang))
        if len(session.history) > 20:
            session.history = session.history[-20:]

        if persist_to_db:
            self.persist_turn(
                db=db,
                session=session,
                user_msg=message or "",
                assistant_msg=grounded_res.answer,
                language=detected_lang,
                sources_json=grounded_res.retrieved_sources,
            )

        return {
            "session_id": session.session_id,
            "query": message or "",
            "language": detected_lang,
            "answer": grounded_res.answer,
            "reply": grounded_res.answer,
            "key_recommendations": grounded_res.key_recommendations,
            "retrieved_sources": grounded_res.retrieved_sources,
            "sources": grounded_res.retrieved_sources,
            "is_grounded": grounded_res.is_grounded,
            "statutory_disclaimer": grounded_res.statutory_disclaimer,
            "active_crop": session.active_crop,
            "active_disease": session.active_disease,
        }

    def _expand_query_with_history(
        self,
        current_msg: str,
        session: ChatSession,
        memory_dict: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Enriches follow-up questions with prior session entities and FarmerMemory context."""
        msg_clean = (current_msg or "").strip()
        msg_lower = msg_clean.lower()
        tokens = msg_clean.split()

        crop_ctx = session.active_crop or (memory_dict or {}).get("active_crop") or ""
        disease_ctx = session.active_disease or ""
        stage_ctx = (memory_dict or {}).get("growth_stage") or ""

        is_followup = (
            len(tokens) <= 8
            or any(marker in msg_lower for marker in self.FOLLOWUP_MARKERS)
        )

        parts: List[str] = []
        if crop_ctx and crop_ctx.lower() not in msg_lower:
            parts.append(crop_ctx)
        if is_followup:
            if disease_ctx and disease_ctx.lower() not in msg_lower:
                parts.append(disease_ctx)
            elif session.history:
                # Pull last user turn topic hint if active_disease isn't set
                for prev in reversed(session.history):
                    if prev.role == "user" and prev.content.strip() and prev.content.strip() != msg_clean:
                        prev_tokens = prev.content.strip().split()[:6]
                        parts.append(" ".join(prev_tokens))
                        break
            if stage_ctx and stage_ctx.lower() not in msg_lower:
                parts.append(stage_ctx)

        parts.append(msg_clean)
        return " ".join(p for p in parts if p).strip()


rag_assistant = AgriculturalRAGAssistant()
