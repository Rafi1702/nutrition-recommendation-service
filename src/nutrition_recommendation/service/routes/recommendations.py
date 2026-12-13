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
)
from nutrition_recommendation.service.routes.rules.personalized_food_rules import (
    FOOD_NUTRIENT_REFERENCE_G,
    MAX_RECOMMENDATIONS_PER_MEAL,
    PersonalizedFoodRulesEngine,
    macro_targets_for_calories,
    rank_foods_by_macro_similarity,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import (
    ConsumeEntity,
    FoodEntity,
    MealType,
    UserProfileEntity,
)

router = APIRouter()

MAX_PORTION_G = 1000
MealName = Literal["breakfast", "lunch", "dinner"]
MEAL_TYPES: tuple[tuple[MealName, MealType], ...] = (
    ("breakfast", MealType.BREAKFAST),
    ("lunch", MealType.LUNCH),
    ("dinner", MealType.DINNER),
)


def _today_consumed_macros(
    db: Session,
    profile_id: int,
    meal_type: MealType,
) -> np.ndarray:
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

    macros = np.zeros(3, dtype=float)
    for consume in consumes:
        scale = consume.portion_g / FOOD_NUTRIENT_REFERENCE_G
        macros += np.array(
            (consume.food.carbs, consume.food.protein, consume.food.fat),
            dtype=float,
        ) * scale
    return macros


def _recommend_meal_foods(
    foods: list[FoodEntity],
    remaining_macros: np.ndarray,
    meal_type: MealName,
    limit: int = MAX_RECOMMENDATIONS_PER_MEAL,
) -> list[FoodPortionRecommendationDto]:
    if not np.any(remaining_macros > 0):
        return []

    scored_foods = rank_foods_by_macro_similarity(foods, remaining_macros)
    selected_foods = scored_foods[:limit]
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
                meal_type=meal_type,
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


def build_meal_recommendations(
    db: Session,
    foods: list[FoodEntity],
    profile_id: int,
    meal_needs: dict[str, float | None],
    limit: int,
) -> list[FoodPortionRecommendationDto]:
    meal_recommendations: list[FoodPortionRecommendationDto] = []
    for meal_name, meal_type in MEAL_TYPES:
        target_calories = meal_needs[meal_name]
        if target_calories is None or target_calories <= 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"A positive calorie target is required for {meal_name}",
            )

        target_macros = np.array(
            macro_targets_for_calories(target_calories),
            dtype=float,
        )
        consumed_macros = _today_consumed_macros(
            db, profile_id, meal_type
        )
        remaining_macros = np.maximum(0.0, target_macros - consumed_macros)

        meal_recommendations.extend(
            _recommend_meal_foods(foods, remaining_macros, meal_name, limit)
        )

    return meal_recommendations


@router.get("/recommendations", response_model=FoodRecommendationResponseDto)
@async_error_handler
async def recommend_foods(
    request: Request,
    db: Session = Depends(get_db),
    limit: int = Query(
        default=MAX_RECOMMENDATIONS_PER_MEAL,
        gt=0,
        le=MAX_RECOMMENDATIONS_PER_MEAL,
    ),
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

    candidate_foods = (
        db.query(FoodEntity)
        .options(
            joinedload(FoodEntity.group),
            joinedload(FoodEntity.type),
        )
        .filter(FoodEntity.total_calories > 0)
        .order_by(FoodEntity.id)
        .all()
    )

    allergen_rules = PersonalizedFoodRulesEngine(db)
    user_allergens = [
        allergen.name.lower() for allergen in user_profile.allergens
    ]
    expanded_allergens = allergen_rules.expand_user_allergens(user_allergens)
    foods = [
        food
        for food in candidate_foods
        if allergen_rules.evaluate_food(
            {
                "ingredients_text": " ".join(
                    value
                    for value in (
                        food.name,
                        food.group.name if food.group is not None else "",
                        food.type.name if food.type is not None else "",
                    )
                    if value
                )
            },
            user_allergens,
            user_profile.activity,
            expanded_allergens,
        )[0]
    ]

    print(f"foods after allergen filtering: {[food.name for food in foods]}")

    if not foods:
        return FoodRecommendationResponseDto(
            message="Food recommendations retrieved successfully",
            data=FoodRecommendationDataDto(
                user_id=account_id,
                items=[],
            ),
        )

    meal_recommendations = build_meal_recommendations(
        db,
        foods,
        user_profile.id,
        meal_needs,
        limit,
    )

    return FoodRecommendationResponseDto(
        message="Food recommendations retrieved successfully",
        data=FoodRecommendationDataDto(
            user_id=account_id,
            items=meal_recommendations,
        ),
    )