"""
PikVaidya AI — Crop Production, Yield & Farm Economics API Routes
=================================================================
Endpoints:
- POST   /yield/estimate          Crop production advisory & yield range estimation
- POST   /expenses                Record farmer expense across 12 standardized categories
- GET    /expenses                List farmer's saved expenses with filters
- DELETE /expenses/{expense_id}   Delete a saved expense owned by the authenticated farmer
- POST   /profitability/analyze   Analyze cost, revenue, break-even & scenario comparisons
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies import get_current_active_user
from app.models.crop_cycle import CropCycle
from app.models.farm import Farm
from app.models.farm_economics import ExpenseCategory, FarmExpense
from app.models.user import User
from app.schemas.yield_economics import (
    ExpenseCreate,
    ExpenseItemResponse,
    ProfitabilityRequest,
    ProfitabilityResponse,
    YieldEstimateRequest,
    YieldEstimateResponse,
)
from app.services.economics_service import economics_service
from app.services.yield_service import yield_service

router = APIRouter()


def _validate_farm_ownership(farm_id: int, user_id: int, db: Session) -> Farm:
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farm not found.",
        )
    if farm.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this farm.",
        )
    return farm


def _validate_crop_cycle_ownership(crop_cycle_id: int, user_id: int, db: Session) -> CropCycle:
    crop_cycle = (
        db.query(CropCycle)
        .join(Farm, CropCycle.farm_id == Farm.id)
        .filter(CropCycle.id == crop_cycle_id)
        .first()
    )
    if not crop_cycle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Crop cycle not found.",
        )
    if crop_cycle.farm.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this crop cycle.",
        )
    return crop_cycle


@router.post(
    "/yield/estimate",
    response_model=YieldEstimateResponse,
    status_code=status.HTTP_200_OK,
    summary="Estimate crop yield ranges and stage-wise management schedule",
)
def estimate_crop_yield(payload: YieldEstimateRequest) -> YieldEstimateResponse:
    """
    Computes transparent min/expected/max yield ranges, stage-wise management,
    irrigation, nutrient, monitoring, and harvest schedules in en/mr/hi.
    """
    try:
        return yield_service.estimate_yield(payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/expenses",
    response_model=ExpenseItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a farm production expense",
)
def create_farm_expense(
    payload: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> FarmExpense:
    """Persists a farmer-entered expense item under one of the 12 standardized categories."""
    if payload.farm_id is not None:
        _validate_farm_ownership(payload.farm_id, current_user.id, db)

    if payload.crop_cycle_id is not None:
        crop_cycle = _validate_crop_cycle_ownership(payload.crop_cycle_id, current_user.id, db)
        if payload.farm_id is not None and crop_cycle.farm_id != payload.farm_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="crop_cycle_id does not belong to the specified farm_id.",
            )

    expense = FarmExpense(
        user_id=current_user.id,
        farm_id=payload.farm_id,
        crop_cycle_id=payload.crop_cycle_id,
        crop_name=payload.crop_name.strip().lower(),
        category=payload.category,
        amount_inr=payload.amount_inr,
        quantity_note=payload.quantity_note,
        source_type="farmer_entered",
        incurred_date=payload.incurred_date,
        notes=payload.notes,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return expense


@router.get(
    "/expenses",
    response_model=List[ExpenseItemResponse],
    summary="List authenticated farmer's recorded expenses",
)
def list_farm_expenses(
    crop_name: Optional[str] = Query(None, description="Filter by crop name"),
    category: Optional[ExpenseCategory] = Query(None, description="Filter by expense category"),
    farm_id: Optional[int] = Query(None, description="Filter by farm ID"),
    crop_cycle_id: Optional[int] = Query(None, description="Filter by crop cycle ID"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> List[FarmExpense]:
    """Lists saved expenses owned by the current authenticated farmer."""
    query = db.query(FarmExpense).filter(FarmExpense.user_id == current_user.id)
    if crop_name:
        query = query.filter(FarmExpense.crop_name.ilike(crop_name.strip()))
    if category:
        query = query.filter(FarmExpense.category == category)
    if farm_id is not None:
        query = query.filter(FarmExpense.farm_id == farm_id)
    if crop_cycle_id is not None:
        query = query.filter(FarmExpense.crop_cycle_id == crop_cycle_id)

    return (
        query.order_by(desc(FarmExpense.created_at), desc(FarmExpense.id))
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.delete(
    "/expenses/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved farm expense",
)
def delete_farm_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> None:
    """Deletes a saved expense item owned by the current authenticated farmer."""
    expense = db.query(FarmExpense).filter(FarmExpense.id == expense_id).first()
    if not expense:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense record not found.",
        )
    if expense.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this expense record.",
        )

    db.delete(expense)
    db.commit()
    return None


@router.post(
    "/profitability/analyze",
    response_model=ProfitabilityResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze crop profitability, break-even price, and scenario comparisons",
)
def analyze_crop_profitability(
    payload: ProfitabilityRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> ProfitabilityResponse:
    """
    Computes exact production cost, revenue, net profit, cost/acre, cost/unit,
    break-even selling price, yield sensitivity tiers, and alternative scenarios
    from saved DB expenses and/or ad-hoc inline inputs.
    """
    if payload.farm_id is not None:
        _validate_farm_ownership(payload.farm_id, current_user.id, db)
    if payload.crop_cycle_id is not None:
        _validate_crop_cycle_ownership(payload.crop_cycle_id, current_user.id, db)

    try:
        return economics_service.analyze_profitability(
            request=payload,
            user_id=current_user.id,
            db=db,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
