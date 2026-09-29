from fastapi import APIRouter, Query

from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import FoodEntity

router = APIRouter()


@router.get("/")
@async_error_handler
async def get_foods(
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
):
    with SessionLocal() as session:
        query = session.query(FoodEntity).order_by(FoodEntity.id)
        if cursor is not None:
            query = query.filter(FoodEntity.id > cursor)

        foods = query.limit(limit + 1).all()
        has_more = len(foods) > limit
        page = foods[:limit]
        return {
            "items": [food.to_dict() for food in page],
            "next_cursor": page[-1].id if has_more and page else None,
            "has_more": has_more,
        }

