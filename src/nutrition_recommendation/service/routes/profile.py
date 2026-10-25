from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from sqlalchemy import func
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto import (
    DailyTotalConsumptionResponseDto,
    UserProfileResponseDto,
    UserProfileUpdatedResponseDto,
    UserProfileUpdateDto,
)
from nutrition_recommendation.service.dto.profile import (
    DailyTotalConsumptionDataDto,
    UserProfileDataDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    ActivityLevel,
    ConsumeEntity,
    FoodEntity,
    MealType,
    UserProfileEntity,
)

security = HTTPBearer()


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


def _profile_to_dto(
    user_profile: UserProfileEntity,
) -> UserProfileDataDto:
    return UserProfileDataDto(
        id=user_profile.id,
        user_id=user_profile.account_id,
        username=user_profile.account.username,
        age=user_profile.get_age(),
        gender=user_profile.gender,
        weight=user_profile.weight,
        height=user_profile.height,
        activity=user_profile.activity,
        bmi=user_profile.get_bmi(),
        bmr=user_profile.get_bmr(),
        needs=user_profile.get_daily_calorie_distribution(),
    )

@router.get(
    "/profile/daily-total-consumption",
    response_model=DailyTotalConsumptionResponseDto,
    dependencies=[Depends(security)]
)
@async_error_handler
async def get_daily_total_consumption(
    request: Request, db: Session = Depends(get_db)
) -> DailyTotalConsumptionResponseDto:
    account_id = int(request.state.user_id)
    user_profile = check_user_profile_exists(db, account_id)

    totals_by_meal = (
        db.query(ConsumeEntity.meal_type, func.sum(FoodEntity.total_calories))
        .join(FoodEntity, FoodEntity.id == ConsumeEntity.food_id)
        .filter(ConsumeEntity.user_id == user_profile.id)
        .group_by(ConsumeEntity.meal_type)
        .all()
    )
    meal_totals = {MealType.BREAKFAST: 0, MealType.LUNCH: 0, MealType.DINNER: 0}
    for meal_type, total_calories in totals_by_meal:
        meal_totals[meal_type] = total_calories

    return DailyTotalConsumptionResponseDto(
        message="Daily consumption retrieved successfully",
        data=DailyTotalConsumptionDataDto(
            user_id=user_profile.account_id,
            breakfast_total=meal_totals[MealType.BREAKFAST],
            lunch_total=meal_totals[MealType.LUNCH],
            dinner_total=meal_totals[MealType.DINNER],
        ),
    )


@router.get("/profile", response_model=UserProfileResponseDto)
@async_error_handler
async def get_user_profile(
    request: Request,
    db: Session = Depends(get_db),
) -> UserProfileResponseDto:
    account_id = int(request.state.user_id)
    print(f"Fetching user profile for account_id: {account_id}")
    user_profile = (
        db.query(UserProfileEntity)
        .filter(UserProfileEntity.account_id == account_id)
        .first()
    )
    if user_profile is None:
        return UserProfileResponseDto(message="User profile not found", data=None)

    print(f"Retrieved user profile: {user_profile.to_dict()}")
    return UserProfileResponseDto(
        message="User profile retrieved successfully",
        data=_profile_to_dto(user_profile),
    )



@router.put("/profile", response_model=UserProfileUpdatedResponseDto)
@async_error_handler
async def update_user_profile(
    request: Request,
    updated_profile: UserProfileUpdateDto,
    db: Session = Depends(get_db),
) -> UserProfileUpdatedResponseDto:
    account_id = int(request.state.user_id)
    user_profile = check_user_profile_exists(db, account_id)

    for key, value in updated_profile.model_dump(exclude_unset=True).items():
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
    return UserProfileUpdatedResponseDto(
        message="User profile updated successfully",
        data=_profile_to_dto(user_profile),
    )
