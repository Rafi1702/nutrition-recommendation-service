from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import ActivityLevel, UserProfileEntity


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


def _profile_to_dict(
    user_profile: UserProfileEntity,
) -> dict[str, int | float | str | None]:
    return {
        "id": user_profile.id,
        "user_id": user_profile.account_id,
        "username": user_profile.account.username,
        "age": user_profile.age,
        "gender": user_profile.gender,
        "weight": user_profile.weight,
        "height": user_profile.height,
        "activity": user_profile.activity,
        "bmi": user_profile.get_bmi(),
    }

@router.get("/profile/daily-total-consumption")
@async_error_handler
async def get_daily_total_consumption(request: Request, db: Session = Depends(get_db)):
    account_id = int(request.state.user_id)
    user_profile = check_user_profile_exists(db, account_id)
    daily_total_consumption = user_profile.get_daily_total_consumption(db)
    return {
        "user_id": user_profile.account_id,
        "daily_total_consumption": daily_total_consumption,
    }


@router.get("/profile")
@async_error_handler
async def get_user_profile(request: Request, db: Session = Depends(get_db)):
    account_id = int(request.state.user_id)
    print(f"Fetching user profile for account_id: {account_id}")
    user_profile = check_user_profile_exists(db, account_id)
    return _profile_to_dict(user_profile)



@router.put("/profile")
@async_error_handler
async def update_user_profile(
    request: Request,
    updated_profile: dict,
    db: Session = Depends(get_db),
):
    account_id = int(request.state.user_id)
    user_profile = check_user_profile_exists(db, account_id)

    for key, value in updated_profile.items():
        if key in {"age", "gender", "weight", "height", "activity"}:
            if key == "height" and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or value <= 0
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="height must be greater than zero centimeters",
                )
            if key == "activity":
                try:
                    value = ActivityLevel(value).value
                except (TypeError, ValueError) as error:
                    allowed_values = ", ".join(level.value for level in ActivityLevel)
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"activity must be one of: {allowed_values}",
                    ) from error
            setattr(user_profile, key, value)

    db.commit()
    return {
        "message": "User profile updated successfully",
        "profile": _profile_to_dict(user_profile),
    }
