from fastapi import APIRouter, HTTPException, Request, status
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import UserProfileEntity


router = APIRouter()


def check_user_profile_exists(session, account_id: int):
    user_profile = (
        session.query(UserProfileEntity)
        .filter(UserProfileEntity.account_id == account_id)
        .first()
    )
    if not user_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found")
    return user_profile


def _profile_to_dict(user_profile: UserProfileEntity) -> dict[str, int | str]:
    return {
        "id": user_profile.id,
        "user_id": user_profile.account_id,
        "username": user_profile.account.username,
        "age": user_profile.age,
        "gender": user_profile.gender,
        "weight": user_profile.weight,
    }


@router.get("/profile")
@async_error_handler
async def get_user_profile(request: Request):
    account_id = int(request.state.user_id)
    print(f"Fetching user profile for account_id: {account_id}")
    with SessionLocal() as session:
        user_profile = check_user_profile_exists(session, account_id)
        return _profile_to_dict(user_profile)


@router.put("/profile")
@async_error_handler
async def update_user_profile(request: Request, updated_profile: dict):
    account_id = int(request.state.user_id)
    with SessionLocal() as session:
        user_profile = check_user_profile_exists(session, account_id)

        for key, value in updated_profile.items():
            if key in {"age", "gender", "weight"}:
                setattr(user_profile, key, value)
        
        session.commit()
        return {
            "message": "User profile updated successfully",
            "profile": _profile_to_dict(user_profile),
        }

