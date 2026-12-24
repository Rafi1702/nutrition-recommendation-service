from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dependencies import require_user_profile
from nutrition_recommendation.service.dto import (
    FoodRecommendationResponseDto,
)
from nutrition_recommendation.service.dto.food import (
    FoodRecommendationDataDto,
    FoodRecommendationItemDto,
    FoodResponseDto,
)
from nutrition_recommendation.service.routes.rules.personalized_food_rules import (
    MAX_RECOMMENDATIONS_PER_MEAL,
    MEAL_TYPES,
    PersonalizedFoodRulesEngine,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    UserProfileEntity,
)

router = APIRouter()


@router.get("/recommendations", response_model=FoodRecommendationResponseDto)
@async_error_handler
async def recommend_foods(
    user_profile: UserProfileEntity = Depends(require_user_profile),
    db: Session = Depends(get_db),
    limit: int = Query(
        default=MAX_RECOMMENDATIONS_PER_MEAL,
        gt=0,
        le=MAX_RECOMMENDATIONS_PER_MEAL,
    ),
) -> FoodRecommendationResponseDto:
    meal_needs = user_profile.get_daily_calorie_distribution()
    if any(meal_needs[meal_name] is None for meal_name, _ in MEAL_TYPES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Height is required to calculate food recommendations",
        )

    rules = PersonalizedFoodRulesEngine(db)
    user_allergens = [allergen.name.lower() for allergen in user_profile.allergens]
    foods = rules.filter_foods(user_allergens)

    if not foods:
        return FoodRecommendationResponseDto(
            message="Food recommendations retrieved successfully",
            data=FoodRecommendationDataDto(
                breakfast=[],
                lunch=[],
                dinner=[],
            ),
        )

    try:
        meal_recommendations = rules.build_meal_recommendations(
            foods,
            user_profile.id,
            meal_needs,
            limit,
        )
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    #
    # Expectations
    # {breakfast: {breakfast: {
    #  main_dish: [], vegies: [], fruits: [], side_dish: []}}

    grouped_recommendations = {
        "breakfast": [],
        "lunch": [],
        "dinner": [],
    }
    for recommendation in meal_recommendations:
        grouped_recommendations[recommendation.meal_type].append(
            FoodRecommendationItemDto(
                meal_type=recommendation.meal_type,
                food=FoodResponseDto.model_validate(recommendation.food),
                similarity_score=recommendation.similarity_score,
            )
        )

    return FoodRecommendationResponseDto(
        message="Food recommendations retrieved successfully",
        data=FoodRecommendationDataDto(
            breakfast=grouped_recommendations["breakfast"],
            lunch=grouped_recommendations["lunch"],
            dinner=grouped_recommendations["dinner"],
        ),
    )
