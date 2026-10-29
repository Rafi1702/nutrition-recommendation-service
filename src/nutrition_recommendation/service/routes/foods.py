from math import sqrt

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto import (
    FoodListResponseDto,
    FoodRecommendationResponseDto,
)
from nutrition_recommendation.service.dto.food import (
    FoodListDataDto,
    FoodPortionRecommendationDto,
    FoodRecommendationDataDto,
    FoodResponseDto,
    MealMacroTargetsDto,
    MealFoodRecommendationDto,
    QuantifiedFoodNutrientsDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import FoodEntity, UserProfileEntity

router = APIRouter()

MEAL_TYPES = ("breakfast", "lunch", "dinner")
RECOMMENDATIONS_PER_MEAL = 5
FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)


def _macro_targets_for_calories(target_calories: float) -> tuple[float, float, float]:
    return tuple(
        target_calories * ratio / calories_per_gram
        for ratio, calories_per_gram in zip(
            MACRO_CALORIE_RATIOS, MACRO_CALORIES_PER_GRAM, strict=True
        )
    )


def _cosine_similarity(
    food_macros: tuple[float, float, float],
    target_macros: tuple[float, float, float],
) -> float:
    food_magnitude = sqrt(sum(value**2 for value in food_macros))
    target_magnitude = sqrt(sum(value**2 for value in target_macros))
    if food_magnitude == 0 or target_magnitude == 0:
        return 0.0
    return sum(
        food_value * target_value
        for food_value, target_value in zip(food_macros, target_macros, strict=True)
    ) / (food_magnitude * target_magnitude)


@router.get("/", response_model=FoodListResponseDto)
@async_error_handler
async def get_foods(
    db: Session = Depends(get_db),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
) -> FoodListResponseDto:
    query = db.query(FoodEntity).order_by(FoodEntity.id)
    if cursor is not None:
        query = query.filter(FoodEntity.id > cursor)

    foods = query.limit(limit + 1).all()
    has_more = len(foods) > limit
    #TODO: FIlter foods based on rules that user has set, such as allergens, dietary preferences, etc.
    page = foods[:limit]
    return FoodListResponseDto(
        message="Foods retrieved successfully",
        data=FoodListDataDto(
            items=[FoodResponseDto.model_validate(food) for food in page],
            next_cursor=page[-1].id if has_more and page else None,
            has_more=has_more,
        ),
    )


@router.get("/recommendations", response_model=FoodRecommendationResponseDto)
@async_error_handler
async def recommend_foods(
    request: Request,
    db: Session = Depends(get_db),
) -> FoodRecommendationResponseDto:
    account_id = int(request.state.user_id)
    user_profile = (
        db.query(UserProfileEntity)
        .filter(UserProfileEntity.account_id == account_id)
        .first()
    )
    if user_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found",
        )

    meal_needs = user_profile.get_daily_calorie_distribution()
    if any(meal_needs[meal_type] is None for meal_type in MEAL_TYPES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Height is required to calculate food recommendations",
        )

    foods = (
        db.query(FoodEntity)
        .filter(FoodEntity.total_calories > 0)
        .order_by(FoodEntity.id)
        .all()
    )
    if not foods:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No foods are available for recommendations",
        )

    meals: list[MealFoodRecommendationDto] = []
    for meal_type in MEAL_TYPES:
        target_calories = meal_needs[meal_type]
        if target_calories is None or target_calories <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"A positive calorie target is required for {meal_type}",
            )

        target_macros = _macro_targets_for_calories(target_calories)
        foods_by_similarity = []
        for food in foods:
            portion_g = (
                target_calories
                * FOOD_NUTRIENT_REFERENCE_G
                / food.total_calories
            )
            quantified_macros = (
                food.carbs * portion_g / FOOD_NUTRIENT_REFERENCE_G,
                food.protein * portion_g / FOOD_NUTRIENT_REFERENCE_G,
                food.fat * portion_g / FOOD_NUTRIENT_REFERENCE_G,
            )
            similarity = _cosine_similarity(quantified_macros, target_macros)
            foods_by_similarity.append((food, portion_g, similarity))
        foods_by_similarity.sort(key=lambda item: (-item[2], item[0].id))
        foods_by_similarity = foods_by_similarity[:RECOMMENDATIONS_PER_MEAL]

        recommended_foods: list[FoodPortionRecommendationDto] = []
        for food, portion_g, similarity in foods_by_similarity:
            recommended_foods.append(
                FoodPortionRecommendationDto(
                    food=FoodResponseDto.model_validate(food),
                    portion_g=round(portion_g, 2),
                    estimated_calories=round(
                        portion_g
                        * food.total_calories
                        / FOOD_NUTRIENT_REFERENCE_G,
                        2,
                    ),
                    similarity_score=round(similarity, 4),
                    nutrients=QuantifiedFoodNutrientsDto(
                        carbs_g=round(
                            food.carbs * portion_g / FOOD_NUTRIENT_REFERENCE_G, 2
                        ),
                        protein_g=round(
                            food.protein * portion_g / FOOD_NUTRIENT_REFERENCE_G, 2
                        ),
                        fat_g=round(
                            food.fat * portion_g / FOOD_NUTRIENT_REFERENCE_G, 2
                        ),
                        fibre_g=(
                            round(
                                food.fibre * portion_g / FOOD_NUTRIENT_REFERENCE_G,
                                2,
                            )
                            if food.fibre is not None
                            else None
                        ),
                        water_g=round(
                            food.water * portion_g / FOOD_NUTRIENT_REFERENCE_G, 2
                        ),
                    ),
                ),
            )
        meals.append(
            MealFoodRecommendationDto(
                meal_type=meal_type,
                target_calories=target_calories,
                target_macros=MealMacroTargetsDto(
                    carbs_g=round(target_macros[0], 2),
                    protein_g=round(target_macros[1], 2),
                    fat_g=round(target_macros[2], 2),
                ),
                recommended_foods=recommended_foods,
            )
        )

    return FoodRecommendationResponseDto(
        message="Food recommendations retrieved successfully",
        data=FoodRecommendationDataDto(user_id=account_id, meals=meals),
    )
