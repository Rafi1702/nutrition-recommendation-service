from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request

from nutrition_recommendation.service.dto.consume import ConsumeRequestDto
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import ConsumeEntity

router = APIRouter()


def _parse_utc_time(value: str, require_timezone: bool = True) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail="eat_time must be a valid ISO 8601 timestamp",
        ) from error

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        if require_timezone:
            raise HTTPException(status_code=422, detail="eat_time must include a UTC timezone")
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def _format_utc_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _meal_type(value: datetime) -> str:
    if value.hour < 12:
        return "breakfast"
    if value.hour < 17:
        return "lunch"
    return "dinner"


def _to_dict(consume: ConsumeEntity) -> dict[str, int | str | dict[str, int | float | str]]:
    eat_time = _parse_utc_time(consume.eat_time, require_timezone=False)
    return {
        "id": consume.id,
        "user_id": consume.user_id,
        "food": consume.food.to_dict(),
        "eat_time": _format_utc_time(eat_time),
        "meal_type": _meal_type(eat_time),
    }


@router.get("/")
@async_error_handler
async def get_consume_logs(
    request: Request,
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
):
    with SessionLocal() as session:
        query = session.query(ConsumeEntity).filter(
            ConsumeEntity.user_id == int(request.state.user_id)
        ).order_by(ConsumeEntity.id)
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


@router.get("/filter")
@async_error_handler
async def filter_consume_logs(
    eat_time: str = Query(...),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
):
    filter_time = _parse_utc_time(eat_time)
    filter_meal = _meal_type(filter_time)
    with SessionLocal() as session:
        query = session.query(ConsumeEntity).order_by(ConsumeEntity.id)
        if cursor is not None:
            query = query.filter(ConsumeEntity.id > cursor)

        filtered_consumes = []
        for consume in query:
            consume_time = _parse_utc_time(consume.eat_time, require_timezone=False)
            if consume_time.date() == filter_time.date() and _meal_type(consume_time) == filter_meal:
                filtered_consumes.append(consume)
                if len(filtered_consumes) > limit:
                    break

        has_more = len(filtered_consumes) > limit
        page = filtered_consumes[:limit]
        return {
            "items": [_to_dict(consume) for consume in page],
            "next_cursor": page[-1].id if has_more and page else None,
            "has_more": has_more,
        }


@router.post("/")
@async_error_handler
async def consume_foods(request: ConsumeRequestDto):
    eat_time = _format_utc_time(_parse_utc_time(request.eat_time))
    with SessionLocal() as session:
        consume = ConsumeEntity(
            user_id=request.user_id,
            food_id=request.food_id,
            eat_time=eat_time,
        )
        session.add(consume)
        session.commit()
        session.refresh(consume)
        return {
            "message": "Food consumption recorded successfully.",
            "data": _to_dict(consume),
        }
