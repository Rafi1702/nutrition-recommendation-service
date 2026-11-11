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
    ConsumeMealLogsDto,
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


def _group_consume_logs(
    consumes: list[ConsumeEntity],
    meal_types: list[MealType] | None = None,
) -> list[ConsumeMealLogsDto]:
    grouped: dict[MealType, list[ConsumeLogDto]] = {
        meal_type: [] for meal_type in meal_types or []
    }
    for consume in consumes:
        grouped.setdefault(consume.meal_type, []).append(
            ConsumeLogDto.model_validate(consume)
        )

    return [
        ConsumeMealLogsDto(meal_type=meal_type, consumes=meal_consumes)
        for meal_type, meal_consumes in grouped.items()
    ]


def _parse_meal_type(value: str | MealType) -> MealType:
    if isinstance(value, MealType):
        return value

    normalized_value = value.strip().upper()
    if normalized_value in MealType.__members__:
        return MealType[normalized_value]

    try:
        return MealType(int(normalized_value))
    except ValueError as error:
        allowed_values = ", ".join(
            [*MealType.__members__, *(str(meal_type.value) for meal_type in MealType)]
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid mealtype. Expected one of: {allowed_values}",
        ) from error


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
            items=_group_consume_logs(consumes)
        ),
    )


@router.get("/me", response_model=ConsumeLogsPageResponseDto)
@async_error_handler
async def get_user_consume_logs(
    request: Request,
    meal_type: str = Query(
        ...,
        description="Meal type name (BREAKFAST, LUNCH, DINNER) or value (1, 2, 3)",
    ),
    consumed_at: date | None = Query(default=None, alias="consumedAt"),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
    db: Session = Depends(get_db),
) -> ConsumeLogsPageResponseDto:
    account_id = int(request.state.user_id)
    requested_meal_type = _parse_meal_type(meal_type)
    user_profile = (
        db.query(UserProfileEntity)
        .filter(UserProfileEntity.account_id == account_id)
        .first()
    )
    if user_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found",
        )

    query = db.query(ConsumeEntity).filter(
        ConsumeEntity.user_id == user_profile.id,
        ConsumeEntity.meal_type == requested_meal_type,
    )
    if consumed_at is not None:
        query = query.filter(
            func.date(ConsumeEntity.consumed_at) == consumed_at.isoformat()
        )
    if cursor is not None:
        query = query.filter(ConsumeEntity.id > cursor)

    consumes = query.order_by(ConsumeEntity.id).limit(limit + 1).all()
    has_more = len(consumes) > limit
    page = consumes[:limit]
    return ConsumeLogsPageResponseDto(
        message="Consumption logs retrieved successfully",
        data=ConsumeLogsPageDataDto(
            items=_group_consume_logs(page, [requested_meal_type]),
            next_cursor=page[-1].id if has_more and page else None,
            has_more=has_more,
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
            items=_group_consume_logs(page, [meal_type]),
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

    requested_food_ids = {
        food_id for meal in consume_request.meals for food_id in meal.food_ids
    }
    foods = (
        db.query(FoodEntity.id)
        .filter(FoodEntity.id.in_(requested_food_ids))
        .all()
    )
    found_food_ids = {food_id for (food_id,) in foods}
    missing_food_ids = requested_food_ids - found_food_ids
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
    meal_types = [meal.meal_type for meal in consume_request.meals]

    try:
        existing_consumes = (
            db.query(ConsumeEntity)
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type.in_(meal_types),
                func.date(ConsumeEntity.consumed_at) == consumed_date,
            )
            .order_by(ConsumeEntity.id)
            .all()
        )
        consumes_by_meal: dict[MealType, list[ConsumeEntity]] = {
            meal_type: [] for meal_type in meal_types
        }
        for existing_consume in existing_consumes:
            consumes_by_meal[existing_consume.meal_type].append(existing_consume)

        for meal in consume_request.meals:
            meal_consumes = consumes_by_meal[meal.meal_type]
            unique_food_ids = list(dict.fromkeys(meal.food_ids))
            shared_count = min(len(meal_consumes), len(unique_food_ids))
            for existing_consume, food_id in zip(
                meal_consumes[:shared_count],
                unique_food_ids[:shared_count],
                strict=True,
            ):
                existing_consume.food_id = food_id
                existing_consume.portion_g = consume_request.portion_g
                existing_consume.consumed_at = consumed_at

            for existing_consume in meal_consumes[shared_count:]:
                db.delete(existing_consume)

            db.add_all(
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=food_id,
                    meal_type=meal.meal_type,
                    portion_g=consume_request.portion_g,
                    consumed_at=consumed_at,
                )
                for food_id in unique_food_ids[shared_count:]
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
            ConsumeEntity.meal_type.in_(meal_types),
            func.date(ConsumeEntity.consumed_at) == consumed_date,
        )
        .order_by(ConsumeEntity.id)
        .all()
    )
    meal_order = {meal_type: index for index, meal_type in enumerate(meal_types)}
    consumes.sort(key=lambda consume: (meal_order[consume.meal_type], consume.id))
    return ConsumeLogsResponseDto(
        message="Consumption logs updated successfully.",
        data=ConsumeLogsDataDto(
            items=_group_consume_logs(consumes, meal_types)
        ),
    )
