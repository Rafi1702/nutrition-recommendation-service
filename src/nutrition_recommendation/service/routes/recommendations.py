from datetime import UTC, datetime
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from nutrition_recommendation.service.dependencies import require_user_profile
from nutrition_recommendation.service.dto import (
    FoodRecommendationResponseDto,
)
from nutrition_recommendation.service.dto.food import (
    FoodRecommendationItemDto,
    FoodRecommendationDataDto,
    FoodResponseDto,
)
from nutrition_recommendation.service.routes.rules.personalized_food_rules import (
    FOOD_NUTRIENT_REFERENCE_G,
    MAX_RECOMMENDATIONS_PER_MEAL,
    PersonalizedFoodRulesEngine,
    macro_targets_for_calories,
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
        macros += (
            np.array(
                (consume.food.carbs, consume.food.protein, consume.food.fat),
                dtype=float,
            )
            * scale
        )
    return macros


def _recommend_meal_foods(
    foods: list[FoodEntity],
    remaining_macros: np.ndarray,
    meal_type: MealName,
    limit: int = MAX_RECOMMENDATIONS_PER_MEAL,
    personalizedFoodRulesEngine: PersonalizedFoodRulesEngine | None = None,
) -> list[FoodRecommendationItemDto]:
    if personalizedFoodRulesEngine is None:
        raise ValueError("PersonalizedFoodRulesEngine instance is required")

    if not np.any(remaining_macros > 0):
        return []

    scored_foods = personalizedFoodRulesEngine.pick_food_based_on_plate_consumption(
        foods,
        remaining_macros,
        meal_type,
    )

    selected_foods = scored_foods[:limit]
    return [
        FoodRecommendationItemDto(
            meal_type=meal_type,
            food=FoodResponseDto.model_validate(score.food),
            similarity_score=round(score.macro_similarity, 4),
        )
        for score in selected_foods
    ]


def build_meal_recommendations(
    db: Session,
    personalizedFoodRulesEngine: PersonalizedFoodRulesEngine,
    foods: list[FoodEntity],
    profile_id: int,
    meal_needs: dict[str, float | None],
    limit: int,
) -> list[FoodRecommendationItemDto]:
    meal_recommendations: list[FoodRecommendationItemDto] = []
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
        consumed_macros = _today_consumed_macros(db, profile_id, meal_type)
        remaining_macros = np.maximum(0.0, target_macros - consumed_macros)

        meal_recommendations.extend(
            _recommend_meal_foods(
                foods,
                remaining_macros,
                meal_name,
                limit,
                personalizedFoodRulesEngine=personalizedFoodRulesEngine,
            )
        )

    return meal_recommendations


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

    rules = PersonalizedFoodRulesEngine(db)
    user_allergens = [allergen.name.lower() for allergen in user_profile.allergens]
    foods = rules.filter_foods(
        candidate_foods,
        user_allergens,
    )

    if not foods:
        return FoodRecommendationResponseDto(
            message="Food recommendations retrieved successfully",
            data=FoodRecommendationDataDto(
                breakfast=[],
                lunch=[],
                dinner=[],
            ),
        )

    meal_recommendations = build_meal_recommendations(
        db,
        rules,
        foods,
        user_profile.id,
        meal_needs,
        limit,
    )

    grouped_recommendations = {
        "breakfast": [],
        "lunch": [],
        "dinner": [],
    }
    for recommendation in meal_recommendations:
        grouped_recommendations[recommendation.meal_type].append(recommendation)

    return FoodRecommendationResponseDto(
        message="Food recommendations retrieved successfully",
        data=FoodRecommendationDataDto(
            breakfast=grouped_recommendations["breakfast"],
            lunch=grouped_recommendations["lunch"],
            dinner=grouped_recommendations["dinner"],
        ),
    )
