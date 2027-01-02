from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dependencies import require_user_profile
from nutrition_recommendation.service.dto import (
    AllocatedFoodPortionDto,
    AllocatedFoodPortionsDataDto,
    AllocatedFoodPortionsResponseDto,
    FoodRecommendationResponseDto,
)
from nutrition_recommendation.service.dto.food import (
    FoodRecommendationFoodDto,
    FoodRecommendationDataDto,
    food_recommendation_item_from_score,
)
from nutrition_recommendation.service.routes.rules.personalized_food_rules import (
    MAX_RECOMMENDATIONS_PER_MEAL,
    PersonalizedFoodRulesEngine,
)
from nutrition_recommendation.service.routes.rules.allergen_rules import (
    expand_user_allergens,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    UserProfileEntity,
)
from nutrition_recommendation.storage.models.consume import MealType

router = APIRouter()


def _parse_meal_type(value: str | MealType) -> MealType:
    if isinstance(value, MealType):
        return value

    normalized_value = value.strip().lower()
    for meal_type in MealType:
        if normalized_value == meal_type.name.lower():
            return meal_type
    if normalized_value.isdigit():
        try:
            return MealType(int(normalized_value))
        except ValueError:
            pass

    allowed_values = ", ".join(
        [*MealType.__members__, *(str(meal_type.value) for meal_type in MealType)]
    )
    raise ValueError(f"Invalid meal type. Allowed values: {allowed_values}")


@router.get("/recommendations", response_model=FoodRecommendationResponseDto)
@async_error_handler
async def recommend_foods(
    user_profile: UserProfileEntity = Depends(require_user_profile),
    db: Session = Depends(get_db),
    meal_type: str | MealType = "breakfast",
    limit: int = Query(
        default=MAX_RECOMMENDATIONS_PER_MEAL,
        gt=0,
        le=MAX_RECOMMENDATIONS_PER_MEAL,
    ),
) -> FoodRecommendationResponseDto:
    try:
        selected_meal_type = _parse_meal_type(meal_type)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    meal_name = selected_meal_type.name.lower()
    meal_needs = user_profile.get_daily_calorie_distribution()
    if meal_needs.get(meal_name) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Height is required to calculate food recommendations",
        )

    excluded_allergens = expand_user_allergens(db, user_profile.allergens)
    rules = PersonalizedFoodRulesEngine(db, excluded_allergens=excluded_allergens)

    if not rules.foods:
        return FoodRecommendationResponseDto(
            message="Food recommendations retrieved successfully",
            data=FoodRecommendationDataDto(),
        )

    try:
        meal_recommendations = rules.build_meal_recommendations(
            user_profile.id,
            selected_meal_type,
            meal_needs,
            limit,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    grouped_data = {
        food_group.name.lower(): [
            food_recommendation_item_from_score(score) for score in scores
        ]
        for food_group, scores in meal_recommendations.items()
    }

    return FoodRecommendationResponseDto(
        message="Food recommendations retrieved successfully",
        data=FoodRecommendationDataDto(**grouped_data),
    )


@router.get(
    "/recommendations/allocated-portions",
    response_model=AllocatedFoodPortionsResponseDto,
)
@async_error_handler
async def recommend_allocated_portions(
    user_profile: UserProfileEntity = Depends(require_user_profile),
    db: Session = Depends(get_db),
    meal_type: str | MealType = "breakfast",
    limit: int = Query(
        default=MAX_RECOMMENDATIONS_PER_MEAL,
        gt=0,
        le=MAX_RECOMMENDATIONS_PER_MEAL,
    ),
) -> AllocatedFoodPortionsResponseDto:
    try:
        selected_meal_type = _parse_meal_type(meal_type)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    meal_name = selected_meal_type.name.lower()
    meal_needs = user_profile.get_daily_calorie_distribution()
    if meal_needs.get(meal_name) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Height is required to calculate food recommendations",
        )

    excluded_allergens = expand_user_allergens(db, user_profile.allergens)
    rules = PersonalizedFoodRulesEngine(db, excluded_allergens=excluded_allergens)

    if not rules.foods:
        return AllocatedFoodPortionsResponseDto(
            message="Allocated food portions retrieved successfully",
            data=AllocatedFoodPortionsDataDto(),
        )

    try:
        grouped_recommendations = rules.build_meal_recommendations(
            user_profile.id,
            selected_meal_type,
            meal_needs,
            limit,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    items = [
        AllocatedFoodPortionDto(
            food=FoodRecommendationFoodDto.model_validate(score.food),
            portion_g=round(score.portion_g, 2),
            allocated_macros=score.allocated_macros,
            similarity_score=round(score.recommendation_score, 4),
            food_group=score.food.food_group,
        )
        for scores in grouped_recommendations.values()
        for score in scores
    ]

    return AllocatedFoodPortionsResponseDto(
        message="Allocated food portions retrieved successfully",
        data=AllocatedFoodPortionsDataDto(items=items),
    )
