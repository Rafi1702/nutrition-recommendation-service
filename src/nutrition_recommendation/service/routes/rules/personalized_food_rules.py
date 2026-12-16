from dataclasses import Field, dataclass
from math import sqrt
from operator import ge
from time import time
from typing import Annotated, Dict, List, Set, Tuple
from collections.abc import Iterable

from sqlalchemy.orm import Session

from nutrition_recommendation.storage.models.food import AvailableTimes, FoodEntity
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.models.allergens import AllergensEntity

FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)
MEAL_TYPES = ("breakfast", "lunch", "dinner")
MAX_RECOMMENDATIONS_PER_MEAL = 5


def macro_targets_for_calories(
    target_calories: float,
) -> tuple[float, float, float]:
    return tuple(
        target_calories * ratio / calories_per_gram
        for ratio, calories_per_gram in zip(
            MACRO_CALORIE_RATIOS, MACRO_CALORIES_PER_GRAM, strict=True
        )
    )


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


def rank_foods_by_macro_similarity(
    foods: Iterable[FoodEntity],
    # Target macronutrient is the current meal's macronutrient target based on the user's daily calorie distribution and macronutrient ratios.
    target_macros: Iterable[float],
) -> list[tuple[FoodEntity, float]]:
    target_macro_values = tuple(target_macros)
    scored_foods: list[tuple[FoodEntity, float]] = []

    # Score each food based on its macronutrient profile's cosine similarity to the target macronutrient profile.
    for food in foods:
        food_macros = (food.carbs, food.protein, food.fat)

        # Check if any of the food's macronutrient values are negative, which would be invalid for scoring.
        if any(value < 0 for value in food_macros):
            continue
        scored_foods.append(
            (
                food,
                cosine_similarity(food_macros, target_macro_values),
            )
        )

    # Sort foods by similarity score in descending order, and then by food ID in ascending order for tie-breaking.
    scored_foods.sort(key=lambda item: (-item[1], item[0].id or 0))
    return scored_foods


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


def find_best_portions(
    foods: list[FoodEntity],
    user_profile: UserProfileEntity,
    meal_type: str,
) -> MealPortionMatches:
    """Scale foods to meal calorie needs and rank macro profiles by similarity."""
    if meal_type not in MEAL_TYPES:
        raise ValueError(f"Unsupported meal type: {meal_type}")

    target_calories = user_profile.get_daily_calorie_distribution()[meal_type]
    if target_calories is None or target_calories <= 0:
        raise ValueError(f"A positive calorie target is required for {meal_type}")

    target_macros = macro_targets_for_calories(target_calories)
    eligible_foods = [food for food in foods if food.total_calories > 0]
    matches = [
        FoodPortionMatch(
            food=food,
            portion_g=(
                target_calories * FOOD_NUTRIENT_REFERENCE_G / food.total_calories
            ),
            similarity_score=similarity_score,
        )
        for food, similarity_score in rank_foods_by_macro_similarity(
            eligible_foods, target_macros
        )
    ]
    return MealPortionMatches(
        target_calories=target_calories,
        target_macros=target_macros,
        recommendations=matches[:MAX_RECOMMENDATIONS_PER_MEAL],
    )



class PersonalizedFoodRulesEngine:
    def __init__(self, db: Session):
        self.db = db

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

    def __available_times_food_preferences_by_time(local_time: time, food: FoodEntity) -> AvailableTimes:
        """Score food based on its available time and the user's preferred time."""

        hour = local_time.hour

        if 5 <= hour < 10:
            highest_available_time_preference = AvailableTimes.MORNING
        elif 10 <= hour < 15:
            highest_available_time_preference = AvailableTimes.AFTERNOON
        elif 15 <= hour < 18:
            highest_available_time_preference = AvailableTimes.EVENING
        else:
            highest_available_time_preference = AvailableTimes.ANYTIME

        return highest_available_time_preference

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