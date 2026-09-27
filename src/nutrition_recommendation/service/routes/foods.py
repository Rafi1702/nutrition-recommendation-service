from fastapi import APIRouter, HTTPException, status
from nutrition_recommendation.storage.models import FoodEntity
from nutrition_recommendation.storage.db import SessionLocal

router = APIRouter()    

@router.get("/")
async def get_foods():
    with SessionLocal() as session:
        try:
            foods = session.query(FoodEntity).all()
            if not foods:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="No foods found",
                )
            return [food.to_dict() for food in foods]   
        except Exception as e:
            print(f"Error fetching foods: {str(e)}")  # Log the error for debugging
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"An error occurred while fetching foods: {str(e)}",
            )

