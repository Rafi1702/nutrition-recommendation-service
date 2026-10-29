from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto.allergens import (
    AllergenResponseDto,
    AllergensDataDto,
    AllergensPageDataDto,
    AllergensPageResponseDto,
    AllergensResponseDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import AllergensEntity

router = APIRouter()


@router.get("/all", response_model=AllergensResponseDto)
@async_error_handler
async def get_all_allergens(
    db: Session = Depends(get_db),
) -> AllergensResponseDto:
    allergens = db.query(AllergensEntity).order_by(AllergensEntity.id).all()
    return AllergensResponseDto(
        message="Allergens retrieved successfully",
        data=AllergensDataDto(
            message="Allergens retrieved successfully",
            items=[
                AllergenResponseDto.model_validate(allergen)
                for allergen in allergens
            ]
        ),
    )


@router.get("/", response_model=AllergensPageResponseDto)
@async_error_handler
async def get_allergens(
    db: Session = Depends(get_db),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
) -> AllergensPageResponseDto:
    query = db.query(AllergensEntity).order_by(AllergensEntity.id)
    if cursor is not None:
        query = query.filter(AllergensEntity.id > cursor)

    allergens = query.limit(limit + 1).all()
    has_more = len(allergens) > limit
    page = allergens[:limit]
    return AllergensPageResponseDto(
        message="Allergens retrieved successfully",
        data=AllergensPageDataDto(
            items=[AllergenResponseDto.model_validate(allergen) for allergen in page],
            next_cursor=page[-1].id if has_more and page else None,
            has_more=has_more,
        ),
    )