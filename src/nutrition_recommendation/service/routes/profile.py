from fastapi import APIRouter, HTTPException, status
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import UserProfileEntity


router = APIRouter()

def check_user_profile_exists(session, user_id: int):
    user_profile = session.query(UserProfileEntity).filter(UserProfileEntity.id == user_id).first()
    if not user_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found")
    return user_profile

@router.get("/profile/{user_id}")
@async_error_handler
async def get_user_profile(user_id: int):
    with SessionLocal() as session:
        user_profile = check_user_profile_exists(session, user_id)
        
        return {
            "id": user_profile.id,
            "username": user_profile.username,
            "email": user_profile.email,
            "age": user_profile.age,
            "gender": user_profile.gender,
            "height": user_profile.height,
            "weight": user_profile.weight,
        }


@router.put("/profile/{user_id}")
@async_error_handler
async def update_user_profile(user_id: int, updated_profile: dict):
    with SessionLocal() as session:
        user_profile = check_user_profile_exists(session, user_id)

        for key, value in updated_profile.items():
            setattr(user_profile, key, value)
        
        session.commit()
        return {
            "message": "User profile updated successfully",
            "profile": {
                "id": user_profile.id,
                "username": user_profile.username,
                "email": user_profile.email,
                "age": user_profile.age,
                "gender": user_profile.gender,
                "height": user_profile.height,
                "weight": user_profile.weight,
            },
        }

