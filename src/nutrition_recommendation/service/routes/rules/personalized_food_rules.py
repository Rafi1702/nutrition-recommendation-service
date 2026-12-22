from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from nutrition_recommendation.storage.models.food import (
    AvailableTimes,
    FoodEntity,
    FoodGroupEntity,
)
from nutrition_recommendation.storage.models.allergens import AllergensEntity


@dataclass(frozen=True)
class PlateConsumption:
    food_group: Iterable[str]
    weight: float


FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)
MEAL_TYPES = ("breakfast", "lunch", "dinner")
MAX_RECOMMENDATIONS_PER_MEAL = 5
MACRO_SCORE_WEIGHT = 0.8
TIME_SCORE_WEIGHT = 0.2
ANYTIME_SCORE = 0.5
PLATE_CONSUMPTION_WEIGHT = (
    PlateConsumption(["Serealia, Umbi"], 0.33),
    PlateConsumption(
        ["Daging", "Telur", "Ikan", "Kacang-Kacangan", "Ikan/Kerang/Udang"], 0.17
    ),
    PlateConsumption(["Sayur"], 0.33),
    PlateConsumption(["Buah"], 0.17),
)
MEAL_AVAILABLE_TIMES = {
    "breakfast": AvailableTimes.MORNING,
    "lunch": AvailableTimes.AFTERNOON,
    "dinner": AvailableTimes.EVENING,
}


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


class PersonalizedFoodRulesEngine:
    db: Session
    scored_foods: list[FoodRecommendationScore] = []

    def __init__(self, db: Session):
        type(self).db = db
        type(self).scored_foods = []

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

        # sort_by_group = sorted(scored_foods, key=lambda score: score.food.group_id)

        # food_groups = cls.db.query(FoodGroupEntity).all()

        # food_recommendations: list[FoodRecommendationScore] = tuple()

        # for food in scored_foods:
        #     pass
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
        searchable_text = " ".join(
            value
            for value in (
                food.name,
                food.group.name if food.group is not None else "",
                food.type.name if food.type is not None else "",
            )
            if value
        ).casefold()
        return not any(allergen in searchable_text for allergen in allergens)

    @classmethod
    def filter_foods(
        cls,
        foods: Iterable[FoodEntity],
        user_base_allergens: list[str],
    ) -> list[FoodEntity]:
        allergens = cls.expand_user_allergens(user_base_allergens)
        return [food for food in foods if cls.evaluate_food(food, allergens)]
