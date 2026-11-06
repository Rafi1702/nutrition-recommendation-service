from datetime import UTC, datetime
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from scipy.optimize import lsq_linear
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from nutrition_recommendation.service.dto import (
    FoodRecommendationResponseDto,
)
from nutrition_recommendation.service.dto.food import (
    FoodPortionRecommendationDto,
    FoodRecommendationDataDto,
    FoodNutrientsDto,
    FoodResponseDto,
    MealFoodRecommendationDto,
    MealMacroTargetsDto,
)
from nutrition_recommendation.service.routes.food_rules import AllergenRuleEngine
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    ConsumeEntity,
    FoodEntity,
    MealType,
    UserProfileEntity,
)

router = APIRouter()

FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)
MAX_PORTION_G = 1000
RECOMMENDATIONS_PER_MEAL = 5
MealName = Literal["breakfast", "lunch", "dinner"]
MEAL_TYPES: tuple[tuple[MealName, MealType], ...] = (
    ("breakfast", MealType.BREAKFAST),
    ("lunch", MealType.LUNCH),
    ("dinner", MealType.DINNER),
)


def _macro_targets_for_calories(target_calories: float) -> np.ndarray:
    return np.array(
        [
            target_calories * ratio / calories_per_gram
            for ratio, calories_per_gram in zip(
                MACRO_CALORIE_RATIOS, MACRO_CALORIES_PER_GRAM, strict=True
            )
        ],
        dtype=float,
    )


def _cosine_similarity(food_macros: np.ndarray, target_macros: np.ndarray) -> float:
    food_magnitude = float(np.linalg.norm(food_macros))
    target_magnitude = float(np.linalg.norm(target_macros))
    if food_magnitude == 0 or target_magnitude == 0:
        return 0.0
    return float(np.dot(food_macros, target_macros) / (food_magnitude * target_magnitude))


def _today_consumed_nutrients(
    db: Session,
    profile_id: int,
    meal_type: MealType,
) -> tuple[float, np.ndarray]:
    today = datetime.now(UTC).date().isoformat()
    consumes = (
        db.query(ConsumeEntity)
        .options(joinedload(ConsumeEntity.food))
        .filter(
            ConsumeEntity.user_id == profile_id,
            ConsumeEntity.meal_type == meal_type,
            func.date(ConsumeEntity.consumed_at) == today,
        )
        .all()
    )

    calories = 0.0
    macros = np.zeros(3, dtype=float)
    for consume in consumes:
        scale = consume.portion_g / FOOD_NUTRIENT_REFERENCE_G
        calories += consume.food.total_calories * scale
        macros += np.array(
            (consume.food.carbs, consume.food.protein, consume.food.fat),
            dtype=float,
        ) * scale
    return calories, macros


def _recommend_meal_foods(
    foods: list[FoodEntity],
    remaining_macros: np.ndarray,
) -> list[FoodPortionRecommendationDto]:
    if not np.any(remaining_macros > 0):
        return []

    scored_foods = []
    for food in foods:
        food_macros = np.array((food.carbs, food.protein, food.fat), dtype=float)
        if np.any(food_macros < 0):
            continue
        scored_foods.append(
            (
                food,
                _cosine_similarity(food_macros, remaining_macros),
            )
        )

    scored_foods.sort(
        key=lambda item: (-item[1], item[0].id or 0)
    )
    selected_foods = scored_foods[:RECOMMENDATIONS_PER_MEAL]
    if not selected_foods:
        return []

    matrix = np.array(
        [
            (food.carbs, food.protein, food.fat)
            for food, _ in selected_foods
        ],
        dtype=float,
    ).T / FOOD_NUTRIENT_REFERENCE_G
    result = lsq_linear(
        matrix,
        remaining_macros,
        bounds=(0, MAX_PORTION_G),
    )
    if not result.success:
        raise RuntimeError(f"Food portion optimization failed: {result.message}")

    recommendations: list[FoodPortionRecommendationDto] = []
    for (food, similarity_score), portion_g in zip(
        selected_foods, result.x, strict=True
    ):
        if portion_g <= 0.01:
            continue
        recommendations.append(
            FoodPortionRecommendationDto(
                food=FoodResponseDto.model_validate(food),
                portion_g=round(float(portion_g), 2),
                estimated_calories=round(
                    float(portion_g)
                    * food.total_calories
                    / FOOD_NUTRIENT_REFERENCE_G,
                    2,
                ),
                similarity_score=round(similarity_score, 4),
                nutrients=FoodNutrientsDto(
                    carbs=round(food.carbs * portion_g / 100, 2),
                    protein=round(food.protein * portion_g / 100, 2),
                    fat=round(food.fat * portion_g / 100, 2),
                    fibre=(
                        round(food.fibre * portion_g / 100, 2)
                        if food.fibre is not None
                        else None
                    ),
                    water=round(food.water * portion_g / 100, 2),
                ),
            )
        )
    return recommendations


@router.get("/recommendations", response_model=FoodRecommendationResponseDto)
@async_error_handler
async def recommend_foods(
    request: Request,
    db: Session = Depends(get_db),
    cursor: int | None = Query(default=None, gt=0),
    limit: int = Query(default=20, gt=0, le=100),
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
    if any(meal_needs[meal_name] is None for meal_name, _ in MEAL_TYPES):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Height is required to calculate food recommendations",
        )

    foods_query = (
        db.query(FoodEntity)
        .filter(FoodEntity.total_calories > 0)
        .order_by(FoodEntity.id)
    )
    if cursor is not None:
        foods_query = foods_query.filter(FoodEntity.id > cursor)

    foods_with_extra = foods_query.limit(limit + 1).all()
    has_more = len(foods_with_extra) > limit
    foods_page = foods_with_extra[:limit]

    allergen_rules = AllergenRuleEngine()
    user_allergens = [
        allergen.name.lower() for allergen in user_profile.allergens
    ]
    foods = [
        food
        for food in foods_page
        if allergen_rules.evaluate_food(
            {"ingredients_text": food.name}, user_allergens
        )[0]
    ]
    if not foods:
        return FoodRecommendationResponseDto(
            message="Food recommendations retrieved successfully",
            data=FoodRecommendationDataDto(
                user_id=account_id,
                items=[],
                next_cursor=foods_page[-1].id if has_more and foods_page else None,
                has_more=has_more,
            ),
        )

    meals = []
    for meal_name, meal_type in MEAL_TYPES:
        target_calories = meal_needs[meal_name]
        if target_calories is None or target_calories <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"A positive calorie target is required for {meal_name}",
            )

        target_macros = _macro_targets_for_calories(target_calories)
        consumed_calories, consumed_macros = _today_consumed_nutrients(
            db, user_profile.id, meal_type
        )
        remaining_calories = max(0.0, target_calories - consumed_calories)
        remaining_macros = np.maximum(0.0, target_macros - consumed_macros)

        meals.append(
            MealFoodRecommendationDto(
                meal_type=meal_name,
                target_calories=round(remaining_calories, 2),
                target_macros=MealMacroTargetsDto(
                    carbs=round(float(remaining_macros[0]), 2),
                    protein=round(float(remaining_macros[1]), 2),
                    fat=round(float(remaining_macros[2]), 2),
                ),
                recommended_foods=_recommend_meal_foods(foods, remaining_macros),
            )
        )

    return FoodRecommendationResponseDto(
        message="Food recommendations retrieved successfully",
        data=FoodRecommendationDataDto(
            user_id=account_id,
            items=meals,
            next_cursor=foods_page[-1].id if has_more and foods_page else None,
            has_more=has_more,
        ),
    )
