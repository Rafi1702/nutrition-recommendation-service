
from typing import Any

from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    ConsumeEntity,
    FoodEntity,
    MealType,
    UserProfileEntity,
)
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload


router = APIRouter()

@router.get("", response_model=Any)
@async_error_handler
def get_health_problems(
    db: Session = Depends(get_db),
    profile_id: int = Query(..., ge=1),
) -> Any:
    profile = db.query(UserProfileEntity).filter(UserProfileEntity.id == profile_id).first()
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User profile with id {profile_id} not found",
        )
    health_problems = profile.health_problems
    return {"health_problems": health_problems}