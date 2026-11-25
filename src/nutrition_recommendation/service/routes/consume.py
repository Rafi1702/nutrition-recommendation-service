import base64
import binascii
import json
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload

from nutrition_recommendation.service.dto import (
    ConsumeLogsPageResponseDto,
    ConsumeLogsResponseDto,
    ConsumeRequestDto,
)
from nutrition_recommendation.service.dto.consume import (
    ConsumeDateLogDto,
    ConsumeDateLogsDto,
    ConsumeLogDto,
    ConsumeLogsDataDto,
    ConsumeLogsPageDataDto,
    ConsumeLogsPersonalPageDataDto,
    ConsumeLogsPersonalPageResponseDto,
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
        ConsumeMealLogsDto(
            meal_type=meal_type.name.lower(),
            consumes=meal_consumes,
        )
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


def _encode_consume_cursor(consumed_at: datetime | None, consume_id: int) -> str:
    if consumed_at is not None:
        consumed_at = (
            consumed_at.replace(tzinfo=UTC)
            if consumed_at.tzinfo is None
            else consumed_at.astimezone(UTC)
        )
    payload = json.dumps(
        {
            "consumed_at": (
                consumed_at.isoformat() if consumed_at is not None else None
            ),
            "id": consume_id,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_consume_cursor(cursor: str) -> tuple[datetime | None, int]:
    try:
        padded_cursor = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(
            base64.b64decode(padded_cursor, altchars=b"-_", validate=True)
        )
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid consume cursor",
        ) from error

    if (
        not isinstance(payload, dict)
        or "consumed_at" not in payload
        or type(payload.get("id")) is not int
        or payload["id"] <= 0
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid consume cursor",
        )

    consumed_at_value = payload.get("consumed_at")
    if consumed_at_value is None:
        return None, payload["id"]
    if not isinstance(consumed_at_value, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid consume cursor",
        )

    try:
        consumed_at = datetime.fromisoformat(consumed_at_value)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid consume cursor",
        ) from error
    if consumed_at.tzinfo is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid consume cursor",
        )
    return consumed_at.astimezone(UTC), payload["id"]


def _decode_grouped_consume_cursor(cursor: str) -> date:
    try:
        parsed_date = datetime.strptime(cursor, "%y%m%d").date()
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid grouped consume cursor",
        ) from error
    if parsed_date.strftime("%y%m%d") != cursor:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid grouped consume cursor",
        )
    return parsed_date


def _group_consume_logs_by_date(
    consumes: list[ConsumeEntity],
) -> list[ConsumeDateLogsDto]:
    grouped: dict[str | None, list[ConsumeDateLogDto]] = {}
    for consume in consumes:
        consumed_at = consume.consumed_at
        if consumed_at is not None:
            consumed_at = (
                consumed_at.replace(tzinfo=UTC)
                if consumed_at.tzinfo is None
                else consumed_at.astimezone(UTC)
            )
        date_key = consumed_at.strftime("%y%m%d") if consumed_at is not None else None
        grouped.setdefault(date_key, []).append(
            ConsumeDateLogDto(
                id=consume.id,
                meal_type=consume.meal_type.name.lower(),
                food=consume.food,
                portion_g=consume.portion_g,
                consumed_at=consume.consumed_at,
            )
        )

    return [
        ConsumeDateLogsDto(consumed_at=date_key, consumes=date_consumes)
        for date_key, date_consumes in grouped.items()
    ]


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


@router.get("/me", response_model=ConsumeLogsPersonalPageResponseDto)
@async_error_handler
async def get_user_consume_logs(
    request: Request,
    meal_type: str | None = Query(
        default=None,
        description="Meal type name or value. Optional when group_by=consumed_at.",
    ),
    group_by: Literal["consumed_at"] | None = Query(
        default=None,
        description="Group results by UTC consumed date.",
    ),
    consumed_at: date | None = Query(default=None),
    start_date: date | None = Query(
        default=None,
        description="Inclusive start date for filtering (YYYY-MM-DD, UTC)",
    ),
    end_date: date | None = Query(
        default=None,
        description="Inclusive end date for filtering (YYYY-MM-DD, UTC)",
    ),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, gt=0, le=100),
    db: Session = Depends(get_db),
) -> ConsumeLogsPersonalPageResponseDto:
    if consumed_at is not None and (start_date is not None or end_date is not None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="consumed_at cannot be combined with start_date or end_date",
        )
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date must be on or before end_date",
        )
    if group_by is None and meal_type is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="meal_type is required unless group_by=consumed_at",
        )

    account_id = int(request.state.user_id)
    requested_meal_type = (
        _parse_meal_type(meal_type) if meal_type is not None else None
    )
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

    query = db.query(ConsumeEntity).filter(ConsumeEntity.user_id == user_profile.id)
    if requested_meal_type is not None:
        query = query.filter(ConsumeEntity.meal_type == requested_meal_type)
    if consumed_at is not None:
        start_date = end_date = consumed_at
    if start_date is not None:
        start_of_day = datetime.combine(start_date, time.min, tzinfo=UTC)
        query = query.filter(ConsumeEntity.consumed_at >= start_of_day)
    if end_date is not None:
        end_of_day = datetime.combine(
            end_date + timedelta(days=1),
            time.min,
            tzinfo=UTC,
        )
        query = query.filter(ConsumeEntity.consumed_at < end_of_day)
    if cursor is not None:
        if group_by == "consumed_at":
            cursor_date = _decode_grouped_consume_cursor(cursor)
            query = query.filter(
                or_(
                    func.date(ConsumeEntity.consumed_at) <= cursor_date,
                    ConsumeEntity.consumed_at.is_(None),
                )
            )
        else:
            cursor_consumed_at, cursor_id = _decode_consume_cursor(cursor)
            if cursor_consumed_at is None:
                query = query.filter(
                    ConsumeEntity.consumed_at.is_(None),
                    ConsumeEntity.id < cursor_id,
                )
            else:
                query = query.filter(
                    or_(
                        ConsumeEntity.consumed_at < cursor_consumed_at,
                        and_(
                            ConsumeEntity.consumed_at == cursor_consumed_at,
                            ConsumeEntity.id < cursor_id,
                        ),
                        ConsumeEntity.consumed_at.is_(None),
                    )
                )

    if group_by == "consumed_at":
        consume_dates = (
            query.with_entities(
                func.date(ConsumeEntity.consumed_at).label("consumed_date")
            )
            .distinct()
            .order_by(func.date(ConsumeEntity.consumed_at).desc().nullslast())
            .limit(limit + 1)
            .all()
        )
        has_more = len(consume_dates) > limit
        page_dates = [row.consumed_date for row in consume_dates[:limit]]
        date_values = [
            consumed_date for consumed_date in page_dates if consumed_date is not None
        ]
        date_conditions = []
        if date_values:
            date_conditions.append(
                func.date(ConsumeEntity.consumed_at).in_(date_values)
            )
        if None in page_dates:
            date_conditions.append(ConsumeEntity.consumed_at.is_(None))

        page_consumes = (
            query.filter(or_(*date_conditions))
            .order_by(
                ConsumeEntity.consumed_at.desc().nullslast(),
                ConsumeEntity.id.desc(),
            )
            .all()
            if date_conditions
            else []
        )
        items = _group_consume_logs_by_date(page_consumes)
        last_page_date = page_dates[-1] if page_dates else None
        next_cursor = (
            (
                date.fromisoformat(str(last_page_date)) - timedelta(days=1)
            ).strftime("%y%m%d")
            if has_more and page_consumes and last_page_date is not None
            else None
        )
    else:
        consumes = (
            query.order_by(
                ConsumeEntity.consumed_at.desc().nullslast(),
                ConsumeEntity.id.desc(),
            )
            .limit(limit + 1)
            .all()
        )
        has_more = len(consumes) > limit
        page = consumes[:limit]
        items = _group_consume_logs(
            page,
            [requested_meal_type] if page and requested_meal_type is not None else None,
        )
        next_cursor = (
            _encode_consume_cursor(page[-1].consumed_at, page[-1].id)
            if has_more and page
            else None
        )

    return ConsumeLogsPersonalPageResponseDto(
        message="Consumption logs retrieved successfully",
        data=ConsumeLogsPersonalPageDataDto(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        ),
    )


@router.get("/filter", response_model=ConsumeLogsPageResponseDto)
@async_error_handler
async def filter_consume_logs(
    db: Session = Depends(get_db),
    meal_type: MealType = Query(...),
    cursor: int | None = Query(default=None, ge=0),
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
    print(f"Received consume request: {consume_request}")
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
        for meal in consume_request.meals:
            unique_food_ids = list(dict.fromkeys(meal.food_ids))
            db.add_all(
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=food_id,
                    meal_type=meal.meal_type,
                    portion_g=consume_request.portion_g,
                    consumed_at=consumed_at,
                )
                for food_id in unique_food_ids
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
