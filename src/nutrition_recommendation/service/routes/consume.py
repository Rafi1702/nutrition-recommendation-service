from fastapi import APIRouter

from nutrition_recommendation.service.dto.consume import (
    ConsumeFilterRequestDto,
    ConsumeRequestDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import ConsumeEntity

router = APIRouter()


def _to_dict(consume: ConsumeEntity) -> dict[str, int | str]:
    return {
        "id": consume.id,
        "user_id": consume.user_id,
        "food_id": consume.food_id,
        "eat_time": consume.eat_time,
    }


@router.get("/")
@async_error_handler
async def get_consume_logs():
    with SessionLocal() as session:
        consumes = session.query(ConsumeEntity).order_by(ConsumeEntity.id).all()
        return [_to_dict(consume) for consume in consumes]


@router.post("/filter")
@async_error_handler
async def filter_consume_logs(request: ConsumeFilterRequestDto):
    with SessionLocal() as session:
        consumes = (
            session.query(ConsumeEntity)
            .filter(ConsumeEntity.eat_time == request.eat_time)
            .order_by(ConsumeEntity.id)
            .all()
        )
        return [_to_dict(consume) for consume in consumes]


@router.post("/")
@async_error_handler
async def consume_foods(request: ConsumeRequestDto):
    with SessionLocal() as session:
        consume = ConsumeEntity(
            user_id=request.user_id,
            food_id=request.food_id,
            eat_time=request.eat_time,
        )
        session.add(consume)
        session.commit()
        session.refresh(consume)
        return {
            "message": "Food consumption recorded successfully.",
            "data": _to_dict(consume),
        }
