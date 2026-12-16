from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from math import sqrt
from typing import Dict, List, Set, Tuple

from sqlalchemy.orm import Session

from nutrition_recommendation.storage.models.food import AvailableTimes, FoodEntity
from nutrition_recommendation.storage.models.user import UserProfileEntity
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
class FoodPortionMatch:
    food: FoodEntity
    portion_g: float
    similarity_score: float


@dataclass(frozen=True)
class MealPortionMatches:
    target_calories: float
    target_macros: tuple[float, float, float]
    recommendations: list[FoodPortionMatch]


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

        scored_foods.sort(
            key=lambda score: (
                -score.recommendation_score,
                -score.macro_similarity,
                score.food.id or 0,
            )
        )
        return scored_foods

    @classmethod
    def find_best_portions(
        cls,
        foods: list[FoodEntity],
        user_profile: UserProfileEntity,
        meal_type: str,
        requested_at: datetime,
    ) -> MealPortionMatches:
        """Scale foods to meal calorie needs and rank using macro and time fit."""
        if meal_type not in MEAL_TYPES:
            raise ValueError(f"Unsupported meal type: {meal_type}")

        target_calories = user_profile.get_daily_calorie_distribution()[meal_type]
        if target_calories is None or target_calories <= 0:
            raise ValueError(f"A positive calorie target is required for {meal_type}")

        target_macros = macro_targets_for_calories(target_calories)
        eligible_foods = [food for food in foods if food.total_calories > 0]
        matches = [
            FoodPortionMatch(
                food=score.food,
                portion_g=(
                    target_calories * FOOD_NUTRIENT_REFERENCE_G
                    / score.food.total_calories
                ),
                similarity_score=score.macro_similarity,
            )
            for score in cls.rank_foods(
                eligible_foods,
                target_macros,
                requested_at,
            )
        ]
        return MealPortionMatches(
            target_calories=target_calories,
            target_macros=target_macros,
            recommendations=matches[:MAX_RECOMMENDATIONS_PER_MEAL],
        )

    def expand_user_allergens(self, user_base_allergens: List[str]) -> Set[str]:
        """Expand the user's base allergens to include related keywords from the database."""
        allergen_names = {allergen.lower() for allergen in user_base_allergens}
        expanded = set(allergen_names)
        allergens = (
            self.db.query(AllergensEntity)
            .filter(AllergensEntity.name.in_(allergen_names))
            .all()
        )
        for allergen in allergens:
            expanded.update(keyword.keyword.lower() for keyword in allergen.keywords)
        return expanded

    def evaluate_food(
        self,
        food_item: Dict,
        user_base_allergens: List[str],
        user_activity: str,
        expanded_allergens: Set[str] | None = None,
    ) -> Tuple[bool, str]:
        all_user_allergens = (
            expanded_allergens  
            if expanded_allergens is not None
            else self.expand_user_allergens(user_base_allergens)
        )
        
        food_tags: Set[str] = set(food_item.get("tags", []))
        food_ingredients_text: str = food_item.get("ingredients_text", "").lower()

        # Check if any of the food tags match the user's allergens
        direct_matches = food_tags.intersection(all_user_allergens)
        if direct_matches:
            return False, f"Not allowed: {list(direct_matches)}"

        # Check if any of the food ingredients text contains the user's allergens
        for allergen in all_user_allergens:
            if allergen in food_ingredients_text:
                return False, f"Not allowed: Ingredient text mentions '{allergen}'"

        # if user_activity.lower() == "sedentary" and "high sugar" in food_tags:
        #     return False, "Not allowed: High sugar food for sedentary users"

        return True, "Allowed for consumption"

    def filter_foods(
        self,
        foods: Iterable[FoodEntity],
        user_base_allergens: List[str],
        user_activity: str,
    ) -> list[FoodEntity]:
        expanded_allergens = self.expand_user_allergens(user_base_allergens)
        filtered_foods = []
        for food in foods:
            food_item = {
                "ingredients_text": " ".join(
                    value
                    for value in (
                        food.name,
                        food.group.name if food.group is not None else "",
                        food.type.name if food.type is not None else "",
                    )
                    if value
                )
            }
            is_allowed, _ = self.evaluate_food(
                food_item,
                user_base_allergens,
                user_activity,
                expanded_allergens,
            )
            if is_allowed:
                filtered_foods.append(food)
        return filtered_foods