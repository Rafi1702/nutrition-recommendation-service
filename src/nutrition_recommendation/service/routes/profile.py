import calendar
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from sqlalchemy import func
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto import (
    DailyTotalConsumptionResponseDto,
    UserProfileCreatedResponseDto,
    UserProfileCreateDto,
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
    AllergensEntity,
    ConsumeEntity,
    FoodEntity,
    GenderEnum,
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
        birth=user_profile.birth.date(),
        allergen_ids=[allergen.id for allergen in user_profile.allergens]
    )


def _validate_profile_fields(
    *, gender: str | None, height: int | None, activity: str | None
) -> tuple[str | None, str | None]:
    if gender is not None:
        try:
            gender = GenderEnum(gender).value
        except ValueError as error:
            allowed_values = ", ".join(value.value for value in GenderEnum)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"gender must be one of: {allowed_values}",
            ) from error

    if height is not None and height <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="height must be greater than zero centimeters",
        )

    if activity is not None:
        try:
            activity = ActivityLevel(activity).value
        except ValueError as error:
            allowed_values = ", ".join(level.value for level in ActivityLevel)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"activity must be one of: {allowed_values}",
            ) from error

    return gender, activity


def _get_allergens(db: Session, allergen_ids: list[int]) -> list[AllergensEntity]:
    allergen_ids = list(dict.fromkeys(allergen_ids))
    allergens = (
        db.query(AllergensEntity)
        .filter(AllergensEntity.id.in_(allergen_ids))
        .all()
        if allergen_ids
        else []
    )
    allergens_by_id = {allergen.id: allergen for allergen in allergens}
    if len(allergens_by_id) != len(allergen_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more allergen IDs do not exist",
        )
    return [allergens_by_id[allergen_id] for allergen_id in allergen_ids]


def _birth_from_age(age: int) -> datetime:
    today = date.today()
    birth_year = today.year - age
    birth_day = min(today.day, calendar.monthrange(birth_year, today.month)[1])
    return datetime.combine(date(birth_year, today.month, birth_day), time.min)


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


@router.post(
    "/profile",
    response_model=UserProfileCreatedResponseDto,
    status_code=status.HTTP_201_CREATED,
)
@async_error_handler
async def create_user_profile(
    request: Request,
    new_profile: UserProfileCreateDto,
    db: Session = Depends(get_db),
) -> UserProfileCreatedResponseDto:
    account_id = int(request.state.user_id)
    if (
        db.query(UserProfileEntity)
        .filter(UserProfileEntity.account_id == account_id)
        .first()
        is not None
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User profile already exists",
        )

    if new_profile.birth > date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="birth must not be in the future",
        )

    gender, activity = _validate_profile_fields(
        gender=new_profile.gender,
        height=new_profile.height,
        activity=new_profile.activity,
    )
    allergens = _get_allergens(db, new_profile.allergen_ids)
    user_profile = UserProfileEntity(
        birth=datetime.combine(new_profile.birth, time.min),
        gender=gender,
        weight=new_profile.weight,
        height=new_profile.height,
        activity=activity or ActivityLevel.SEDENTARY.value,
        account_id=account_id,
        allergens=allergens,
    )
    db.add(user_profile)
    db.commit()
    db.refresh(user_profile)
    return UserProfileCreatedResponseDto(
        message="User profile created successfully",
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

    updates = updated_profile.model_dump(exclude_unset=True)
    age = updates.pop("age", None)
    if "height" in updates and updates["height"] is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="height is required",
        )
    gender, activity = _validate_profile_fields(
        gender=updates.get("gender"),
        height=updates.get("height"),
        activity=updates.get("activity"),
    )
    if gender is not None:
        updates["gender"] = gender
    if activity is not None:
        updates["activity"] = activity

    if "allergen_ids" in updates:
        user_profile.allergens = _get_allergens(db, updates.pop("allergen_ids"))

    if age is not None:
        user_profile.birth = _birth_from_age(age)

    for key, value in updates.items():
        if key in {"age", "gender", "weight", "height", "activity"}:
            setattr(user_profile, key, value)

    db.commit()
    return UserProfileUpdatedResponseDto(
        message="User profile updated successfully",
        data=_profile_to_dto(user_profile),
    )
