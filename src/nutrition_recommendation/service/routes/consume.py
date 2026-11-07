from datetime import UTC, date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from nutrition_recommendation.service.dto import (
    ConsumeLogsPageResponseDto,
    ConsumeLogsResponseDto,
    ConsumeRequestDto,
)
from nutrition_recommendation.service.dto.consume import (
    ConsumeLogDto,
    ConsumeLogsDataDto,
    ConsumeLogsPageDataDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    ConsumeEntity,
    FoodEntity,
    MealType,
    UserProfileEntity,
)

router = APIRouter()


@router.get("/", response_model=ConsumeLogsResponseDto)
@async_error_handler
async def get_consume_logs(
    db: Session = Depends(get_db),
    mealtype: MealType | None = None,
) -> ConsumeLogsResponseDto:
    query = db.query(ConsumeEntity)
    if mealtype is not None:
        query = query.filter(ConsumeEntity.meal_type == mealtype)

    consumes = query.order_by(ConsumeEntity.id).all()
    return ConsumeLogsResponseDto(
        message="Consumption logs retrieved successfully",
        data=ConsumeLogsDataDto(
            items=[ConsumeLogDto.model_validate(consume) for consume in consumes]
        ),
    )


@router.get("/me", response_model=ConsumeLogsResponseDto)
@async_error_handler
async def get_user_consume_logs(
    request: Request,
    db: Session = Depends(get_db),
    mealtype: MealType | None = None,
) -> ConsumeLogsResponseDto:
    current_user_id = int(request.state.user_id)

    query = db.query(ConsumeEntity).filter(ConsumeEntity.user_id == current_user_id)
    if mealtype is not None:
        query = query.filter(ConsumeEntity.meal_type == mealtype)

    consumes = query.order_by(ConsumeEntity.id).all()
    return ConsumeLogsResponseDto(
        message="Consumption logs retrieved successfully",
        data=ConsumeLogsDataDto(
            items=[ConsumeLogDto.model_validate(consume) for consume in consumes]
        ),
    )


@router.get("/filter", response_model=ConsumeLogsPageResponseDto)
@async_error_handler
async def filter_consume_logs(
    db: Session = Depends(get_db),
    meal_type: MealType = Query(...),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
) -> ConsumeLogsPageResponseDto:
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
    return ConsumeLogsPageResponseDto(
        message="Consumption logs retrieved successfully",
        data=ConsumeLogsPageDataDto(
            items=[ConsumeLogDto.model_validate(consume) for consume in page],
            next_cursor=page[-1].id if has_more and page else None,
            has_more=has_more,
        ),
    )


@router.post("/", response_model=ConsumeLogsResponseDto)
@async_error_handler
async def consume_foods(
    consume_request: ConsumeRequestDto,
    request: Request,
    db: Session = Depends(get_db),
) -> ConsumeLogsResponseDto:
    account_id = int(request.state.user_id)
    user_profile = (
        db.query(UserProfileEntity)
        .filter_by(account_id=account_id)
        .first()
    )
    if user_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found",
        )
    profile_id = user_profile.id

    foods = (
        db.query(FoodEntity.id)
        .filter(FoodEntity.id.in_(set(consume_request.food_ids)))
        .all()
    )
    found_food_ids = {food_id for (food_id,) in foods}
    missing_food_ids = set(consume_request.food_ids) - found_food_ids
    if missing_food_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Foods not found: {sorted(missing_food_ids)}",
        )

    consumed_date = date.fromisoformat(consume_request.consumed_at).isoformat()
    consumed_at = datetime.combine(
        date.fromisoformat(consumed_date),
        time.min,
        tzinfo=UTC,
    )

    try:
        existing_consumes = (
            db.query(ConsumeEntity)
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type == consume_request.meal_type,
                func.date(ConsumeEntity.consumed_at) == consumed_date,
            )
            .order_by(ConsumeEntity.id)
            .all()
        )
        requested_food_ids = list(dict.fromkeys(consume_request.food_ids))
        shared_count = min(len(existing_consumes), len(requested_food_ids))
        for consume, food_id in zip(
            existing_consumes[:shared_count],
            requested_food_ids[:shared_count],
            strict=True,
        ):
            consume.food_id = food_id
            consume.portion_g = consume_request.portion_g
            consume.consumed_at = consumed_at

        for consume in existing_consumes[shared_count:]:
            db.delete(consume)

        db.add_all(
            ConsumeEntity(
                user_id=profile_id,
                food_id=food_id,
                meal_type=consume_request.meal_type,
                portion_g=consume_request.portion_g,
                consumed_at=consumed_at,
            )
            for food_id in requested_food_ids[shared_count:]
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    consumes = (
        db.query(ConsumeEntity)
        .options(joinedload(ConsumeEntity.food))
        .filter(
            ConsumeEntity.user_id == profile_id,
            ConsumeEntity.meal_type == consume_request.meal_type,
            func.date(ConsumeEntity.consumed_at) == consumed_date,
        )
        .order_by(ConsumeEntity.id)
        .all()
    )
    return ConsumeLogsResponseDto(
        message="Consumption logs updated successfully.",
        data=ConsumeLogsDataDto(
            items=[ConsumeLogDto.model_validate(consume) for consume in consumes]
        ),
    )
