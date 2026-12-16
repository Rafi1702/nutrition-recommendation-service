from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from math import sqrt

from sqlalchemy import func
from sqlalchemy.orm import Session

from nutrition_recommendation.storage.models.food import AvailableTimes, FoodEntity
from nutrition_recommendation.storage.models.allergens import AllergensEntity

FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)
MEAL_TYPES = ("breakfast", "lunch", "dinner")
MAX_RECOMMENDATIONS_PER_MEAL = 5
MACRO_SCORE_WEIGHT = 0.8
TIME_SCORE_WEIGHT = 0.2
ANYTIME_SCORE = 0.7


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
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def cosine_similarity(
        food_macros: Iterable[float],
        target_macros: Iterable[float],
    ) -> float:
        food_macro_values = tuple(food_macros)
        target_macro_values = tuple(target_macros)
        food_magnitude = sqrt(sum(value**2 for value in food_macro_values))
        target_magnitude = sqrt(sum(value**2 for value in target_macro_values))
        if food_magnitude == 0 or target_magnitude == 0:
            return 0.0
        return sum(
            food_value * target_value
            for food_value, target_value in zip(
                food_macro_values, target_macro_values, strict=True
            )
        ) / (food_magnitude * target_magnitude)

    @staticmethod
    def _time_bucket(requested_at: datetime) -> AvailableTimes | None:
        if 5 <= requested_at.hour < 10:
            return AvailableTimes.MORNING
        if 10 <= requested_at.hour < 15:
            return AvailableTimes.AFTERNOON
        if 15 <= requested_at.hour < 22:
            return AvailableTimes.EVENING
        return None

    @classmethod
    def time_score(
        cls,
        food_available_time: AvailableTimes,
        requested_at: datetime,
    ) -> float:
        if food_available_time == AvailableTimes.ANYTIME:
            return ANYTIME_SCORE
        requested_bucket = cls._time_bucket(requested_at)
        if requested_bucket is None:
            return 0.0
        return 1.0 if food_available_time == requested_bucket else 0.0

    @classmethod
    def rank_foods(
        cls,
        foods: Iterable[FoodEntity],
        target_macros: Iterable[float],
        requested_at: datetime,
    ) -> list[FoodRecommendationScore]:
        target_macro_values = tuple(target_macros)
        scored_foods: list[FoodRecommendationScore] = []
        for food in foods:
            food_macros = (food.carbs, food.protein, food.fat)
            if any(value < 0 for value in food_macros):
                continue

            macro_similarity = cls.cosine_similarity(
                food_macros, target_macro_values
            )
            time_score = cls.time_score(food.available_time, requested_at)
            scored_foods.append(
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

        print(f"Ranked {scored_foods} foods based on macro similarity and time score.")

        scored_foods.sort(
            key=lambda score: (
                -score.recommendation_score,
                -score.macro_similarity,
                score.food.id or 0,
            )
        )
        return scored_foods

    def expand_user_allergens(self, user_base_allergens: list[str]) -> set[str]:
        """Expand the user's base allergens to include related keywords from the database."""
        allergen_names = {allergen.casefold() for allergen in user_base_allergens}
        expanded = set(allergen_names)
        allergens = (
            self.db.query(AllergensEntity)
            .filter(func.lower(AllergensEntity.name).in_(allergen_names))
            .all()
        )
        for allergen in allergens:
            expanded.update(keyword.keyword.casefold() for keyword in allergen.keywords)
        return expanded

    @staticmethod
    def evaluate_food(food: FoodEntity, allergens: set[str]) -> bool:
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

    def filter_foods(
        self,
        foods: Iterable[FoodEntity],
        user_base_allergens: list[str],
    ) -> list[FoodEntity]:
        allergens = self.expand_user_allergens(user_base_allergens)
        return [
            food
            for food in foods
            if self.evaluate_food(food, allergens)
        ]