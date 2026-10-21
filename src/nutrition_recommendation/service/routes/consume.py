from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto import (
    ConsumeCreatedResponseDto,
    ConsumeLogsPageResponseDto,
    ConsumeLogsResponseDto,
    ConsumeRequestDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import ConsumeEntity, MealType

router = APIRouter()


def _to_dict(consume: ConsumeEntity) -> dict[str, int | str | dict[str, int | float | str]]:
    return {
        "id": consume.id,
        "user_id": consume.user_id,
        "food": consume.food.to_dict(),
        "meal_type": consume.meal_type.value,
    }


@router.get("/", response_model=ConsumeLogsResponseDto)
@async_error_handler
async def get_consume_logs(
    db: Session = Depends(get_db),
    mealtype: MealType | None = None,
):
    query = db.query(ConsumeEntity)
    if mealtype is not None:
        query = query.filter(ConsumeEntity.meal_type == mealtype)

    consumes = query.order_by(ConsumeEntity.id).all()
    return {"items": [_to_dict(consume) for consume in consumes]}


@router.get("/me", response_model=ConsumeLogsResponseDto)
@async_error_handler
async def get_user_consume_logs(
    request: Request,
    db: Session = Depends(get_db),
    mealtype: MealType | None = None,
):
    current_user_id = int(request.state.user_id)

    query = db.query(ConsumeEntity).filter(ConsumeEntity.user_id == current_user_id)
    if mealtype is not None:
        query = query.filter(ConsumeEntity.meal_type == mealtype)

    consumes = query.order_by(ConsumeEntity.id).all()
    return {"items": [_to_dict(consume) for consume in consumes]}


@router.get("/filter", response_model=ConsumeLogsPageResponseDto)
@async_error_handler
async def filter_consume_logs(
    db: Session = Depends(get_db),
    meal_type: MealType = Query(...),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
):
    query = (
        db.query(ConsumeEntity)
        .filter(ConsumeEntity.meal_type == meal_type)
        .order_by(ConsumeEntity.id)
    )
    if cursor is not None:
        query = query.filter(ConsumeEntity.id > cursor)

    consumes = query.limit(limit + 1).all()
    has_more = len(consumes) > limit
    page = consumes[:limit]
    return {
        "items": [_to_dict(consume) for consume in page],
        "next_cursor": page[-1].id if has_more and page else None,
        "has_more": has_more,
    }


@router.post("/", response_model=ConsumeCreatedResponseDto)
@async_error_handler
async def consume_foods(request: ConsumeRequestDto, db: Session = Depends(get_db)):
    consume = ConsumeEntity(
        user_id=request.user_id,
        food_id=request.food_id,
        meal_type=request.meal_type,
    )
    db.add(consume)
    db.commit()
    db.refresh(consume)
    return {
        "message": "Food consumption recorded successfully.",
        "data": _to_dict(consume),
    }
