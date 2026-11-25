from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto import FoodListResponseDto
from nutrition_recommendation.service.dto.food import (
    FoodListDataDto,
    FoodResponseDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import FoodEntity

router = APIRouter()


@router.get("", response_model=FoodListResponseDto)
@router.get("/", response_model=FoodListResponseDto, include_in_schema=False)
@async_error_handler
async def get_foods(
    db: Session = Depends(get_db),
    cursor: int | None = Query(default=None, ge=0),
    limit: int = Query(default=20, gt=0, le=100),
) -> FoodListResponseDto:
    query = db.query(FoodEntity).order_by(FoodEntity.id)
    if cursor is not None:
        query = query.filter(FoodEntity.id > cursor)

    foods = query.limit(limit + 1).all()
    has_more = len(foods) > limit
    #TODO: FIlter foods based on rules that user has set, such as allergens, dietary preferences, etc.
    page = foods[:limit]
    return FoodListResponseDto(
        message="Foods retrieved successfully",
        data=FoodListDataDto(
            items=[FoodResponseDto.model_validate(food) for food in page],
            next_cursor=page[-1].id if has_more and page else None,
            has_more=has_more,
        ),
    )
