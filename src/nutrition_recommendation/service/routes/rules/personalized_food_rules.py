from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Literal

import numpy as np
from sqlalchemy import and_, func
from sqlalchemy.orm import Session, joinedload

from nutrition_recommendation.storage.models.consume import ConsumeEntity, MealType

from nutrition_recommendation.storage.models.food import (
    AvailableTimes,
    FoodEntity,
    FoodGroupEntity,
)
from nutrition_recommendation.storage.models.allergens import AllergensEntity


class FoodGroupGrouping(Enum):
    VEGETABLE = 0.2
    FRUIT = 0.2
    SIDE_DISH = 0.3
    MAIN_DISH = 0.3


FOOD_GROUPS: dict[FoodGroupGrouping, list[str]] = {
    FoodGroupGrouping.VEGETABLE: ["Sayur"],
    FoodGroupGrouping.FRUIT: ["Buah"],
    FoodGroupGrouping.SIDE_DISH: ["Serelia", "Umbi Berpati"],
    FoodGroupGrouping.MAIN_DISH: [
        "Daging",
        "Ikan/Kerang/Udang dll",
        "Telur",
        "Kacang-kacangan",
    ],
}

FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)
MEAL_TYPES = ("breakfast", "lunch", "dinner")
MAX_RECOMMENDATIONS_PER_MEAL = 5
MACRO_SCORE_WEIGHT = 0.8
TIME_SCORE_WEIGHT = 0.2
ANYTIME_SCORE = 0.5
MEAL_AVAILABLE_TIMES = {
    "breakfast": AvailableTimes.MORNING,
    "lunch": AvailableTimes.AFTERNOON,
    "dinner": AvailableTimes.EVENING,
}

MealName = Literal["breakfast", "lunch", "dinner"]
MEAL_TYPES: tuple[tuple[MealName, MealType], ...] = (
    ("breakfast", MealType.BREAKFAST),
    ("lunch", MealType.LUNCH),
    ("dinner", MealType.DINNER),
)


def macro_targets_for_calories(
    target_calories: float,
) -> tuple[float, float, float]:
    return tuple(
        target_calories * ratio / calories_per_gram
        for ratio, calories_per_gram in zip(
            MACRO_CALORIE_RATIOS, MACRO_CALORIES_PER_GRAM, strict=True
        )
    )


@dataclass(frozen=True)
class FoodRecommendationScore:
    food: FoodEntity
    macro_similarity: float
    time_score: float
    recommendation_score: float


@dataclass(frozen=True)
class PersonalizedFoodRecommendation:
    meal_type: MealName
    food: FoodEntity
    similarity_score: float


class PersonalizedFoodRulesEngine:
    db: Session | None = None
    scored_foods: list[FoodRecommendationScore] = []

    def __init__(self, db: Session | None):
        if db is not None:
            type(self).db = db
        type(self).scored_foods = []

    @classmethod
    def eucledian_distance():
        pass

    @classmethod
    def cosine_similarity(
        cls,
        food_macros: Iterable[float],
        target_macros: Iterable[float],
    ) -> float:
        food_macro_values = tuple(food_macros)
        target_macro_values = tuple(target_macros)
        if len(food_macro_values) != len(target_macro_values):
            raise ValueError("Food and target macro vectors must have the same length")

        food_vector = np.asarray(food_macro_values, dtype=float)
        target_vector = np.asarray(target_macro_values, dtype=float)
        food_magnitude = float(np.linalg.norm(food_vector))
        target_magnitude = float(np.linalg.norm(target_vector))
        if food_magnitude == 0 or target_magnitude == 0:
            return 0.0
        return float(
            np.dot(food_vector, target_vector) / (food_magnitude * target_magnitude)
        )

    @classmethod
    def time_score(
        cls,
        food_available_time: AvailableTimes,
        meal_type: str,
    ) -> float:
        meal_available_time = MEAL_AVAILABLE_TIMES.get(meal_type)
        if meal_available_time is None:
            raise ValueError(f"Unsupported meal type: {meal_type}")
        if food_available_time == AvailableTimes.ANYTIME:
            return ANYTIME_SCORE
        return 1.0 if food_available_time == meal_available_time else 0.0

    @classmethod
    def rank_foods(
        cls,
        foods: Iterable[FoodEntity],
        target_macros: Iterable[float],
        meal_type: str,
    ) -> list[FoodRecommendationScore]:
        target_macro_values = tuple(target_macros)
        cls.scored_foods = []

        for food in foods:
            food_macros = (food.carbs, food.protein, food.fat)
            if any(value < 0 for value in food_macros):
                continue

            macro_similarity = cls.cosine_similarity(food_macros, target_macro_values)
            time_score = cls.time_score(food.available_time, meal_type)
            cls.scored_foods.append(
                FoodRecommendationScore(
                    food=food,
                    macro_similarity=macro_similarity,
                    time_score=time_score,
                    recommendation_score=(
                        MACRO_SCORE_WEIGHT * macro_similarity
                        + TIME_SCORE_WEIGHT * time_score
                    ),
                )
            )

        cls.scored_foods.sort(
            key=lambda score: (
                -score.recommendation_score,
                -score.macro_similarity,
                score.food.group_id,
            )
        )
        return cls.scored_foods

    @classmethod
    def pick_food_based_on_plate_consumption(
        cls,
        foods: Iterable[FoodEntity],
        target_macros: Iterable[float],
        meal_type: str,
    ) -> list[FoodRecommendationScore]:
        """Rank foods for the selected meal."""
        scored_foods = cls.rank_foods(foods, target_macros, meal_type)
        return scored_foods

    @classmethod
    def expand_user_allergens(cls, user_base_allergens: list[str]) -> set[str]:
        """Expand the user's base allergens to include related keywords from the database."""
        allergen_names = {allergen.casefold() for allergen in user_base_allergens}
        expanded = set(allergen_names)
        allergens = (
            cls.db.query(AllergensEntity)
            .filter(func.lower(AllergensEntity.name).in_(allergen_names))
            .all()
        )
        for allergen in allergens:
            expanded.update(keyword.keyword.casefold() for keyword in allergen.keywords)
        return expanded

    @classmethod
    def evaluate_food(cls, food: FoodEntity, allergens: set[str]) -> bool:
        """Check whether any expanded allergen appears in the food description."""
        food_description_fields = (
            food.name,
            food.group.name if food.group is not None else "",
            food.type.name if food.type is not None else "",
        )
        food_description = " ".join(
            field for field in food_description_fields if field
        ).casefold()

        matched_allergens = (
            allergen
            for allergen in allergens
            if allergen in food_description
        )
        return next(matched_allergens, None) is None

    @classmethod
    def filter_foods(
        cls,
        user_base_allergens: list[str] | None = None,
    ) -> list[FoodEntity]:
        foods = (
            cls.db.query(FoodEntity)
            .options(
                joinedload(FoodEntity.group),
                joinedload(FoodEntity.type),
            )
            .filter(
                FoodEntity.total_calories > 0,
                and_(FoodEntity.group_id >= 1, FoodEntity.group_id <= 8),
            )
            .order_by(FoodEntity.group_id)
            .all()
        )

        allergens = cls.expand_user_allergens(user_base_allergens or [])
        return [food for food in foods if cls.evaluate_food(food, allergens)]

    @classmethod
    def today_consumed_macros(
        cls,
        profile_id: int,
        meal_type: MealType,
    ) -> np.ndarray:
        today = datetime.now(UTC).date().isoformat()
        consumes = (
            cls.db.query(ConsumeEntity)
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

    @classmethod
    def recommend_meal_foods(
        cls,
        foods: list[FoodEntity],
        remaining_macros: np.ndarray,
        meal_type: MealName,
        limit: int = MAX_RECOMMENDATIONS_PER_MEAL,
    ) -> list[PersonalizedFoodRecommendation]:
        if not np.any(remaining_macros > 0):
            return []

        selected_foods = cls.pick_food_based_on_plate_consumption(
            foods,
            remaining_macros,
            meal_type,
        )[:limit]
        return [
            PersonalizedFoodRecommendation(
                meal_type=meal_type,
                food=score.food,
                similarity_score=round(score.macro_similarity, 4),
            )
            for score in selected_foods
        ]

    @classmethod
    def build_meal_recommendations(
        cls,
        foods: list[FoodEntity],
        profile_id: int,
        meal_needs: dict[str, float | None],
        limit: int,
    ) -> list[PersonalizedFoodRecommendation]:
        meal_recommendations: list[PersonalizedFoodRecommendation] = []

        for meal_name, meal_type in MEAL_TYPES:
            target_calories = meal_needs[meal_name]
            if target_calories is None or target_calories <= 0:
                raise ValueError(
                    f"A positive calorie target is required for {meal_name}"
                )

            target_macros = np.array(
                macro_targets_for_calories(target_calories),
                dtype=float,
            )
            consumed_macros = cls.today_consumed_macros(profile_id, meal_type)
            remaining_macros = np.maximum(0.0, target_macros - consumed_macros)
            meal_recommendations.extend(
                cls.recommend_meal_foods(
                    foods,
                    remaining_macros,
                    meal_name,
                    limit,
                )
            )

        return meal_recommendations
