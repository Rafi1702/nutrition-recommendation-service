from fastapi import APIRouter, HTTPException, status

from nutrition_recommendation.service.dto.consume import ConsumeRequestDto
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import ConsumeEntity

router = APIRouter()


@router.post("/")
async def consume_foods(request: ConsumeRequestDto):
    with SessionLocal() as session:
        try:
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
                "data": {
                    "id": consume.id,
                    "user_id": consume.user_id,
                    "food_id": consume.food_id,
                    "eat_time": consume.eat_time,
                },
            }
        except Exception as exc:
            print(f"Error recording food consumption: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"An error occurred while recording food consumption: {exc}",
            ) from exc
