from dataclasses import dataclass
from math import sqrt
from typing import Dict, List, Set, Tuple

from nutrition_recommendation.storage.models.food import FoodEntity
from nutrition_recommendation.storage.models.user import UserProfileEntity

FOOD_NUTRIENT_REFERENCE_G = 100
MACRO_CALORIE_RATIOS = (0.5, 0.2, 0.3)
MACRO_CALORIES_PER_GRAM = (4, 4, 9)
MEAL_TYPES = ("breakfast", "lunch", "dinner")
RECOMMENDATIONS_PER_MEAL = 5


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


class NutritionNeedsFoodRecommender:
    """Scale foods to meal calorie needs and rank macro profiles by cosine similarity."""

    def find_best_portions(
        self,
        foods: list[FoodEntity],
        user_profile: UserProfileEntity,
        meal_type: str,
    ) -> MealPortionMatches:
        if meal_type not in MEAL_TYPES:
            raise ValueError(f"Unsupported meal type: {meal_type}")

        target_calories = user_profile.get_daily_calorie_distribution()[meal_type]
        if target_calories is None or target_calories <= 0:
            raise ValueError(f"A positive calorie target is required for {meal_type}")

        target_macros = self._macro_targets_for_calories(target_calories)
        matches = []
        for food in foods:
            if food.total_calories <= 0:
                continue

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
            matches.append(
                FoodPortionMatch(
                    food=food,
                    portion_g=portion_g,
                    similarity_score=self._cosine_similarity(
                        quantified_macros, target_macros
                    ),
                )
            )

        matches.sort(key=lambda match: (-match.similarity_score, match.food.id or 0))
        return MealPortionMatches(
            target_calories=target_calories,
            target_macros=target_macros,
            recommendations=matches[:RECOMMENDATIONS_PER_MEAL],
        )

    @staticmethod
    def _macro_targets_for_calories(
        target_calories: float,
    ) -> tuple[float, float, float]:
        return tuple(
            target_calories * ratio / calories_per_gram
            for ratio, calories_per_gram in zip(
                MACRO_CALORIE_RATIOS, MACRO_CALORIES_PER_GRAM, strict=True
            )
        )

    @staticmethod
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
            for food_value, target_value in zip(
                food_macros, target_macros, strict=True
            )
        ) / (food_magnitude * target_magnitude)

class AllergenRuleEngine:
    def __init__(self):
        # Default hierarchy of allergens and their derivatives
        self.taxonomy_hierarchy: Dict[str, Set[str]] = {
            "dairy": {"Serealia", "whey", "casein", "lactose", "butter", "cheese"},
            "nuts": {"Kacang-kacangan", "almond", "walnut", "cashew", "hazelnut"},
            "gluten": {"wheat", "barley", "rye", "malt"}
        }

    def _expand_user_allergens(self, user_base_allergens: List[str]) -> Set[str]:
        """Aturan 1 (Forward Chaining): Perluas alergen user berdasarkan taksonomi hierarki."""
        expanded = set(user_base_allergens)
        for allergen in user_base_allergens:
            if allergen in self.taxonomy_hierarchy:
                expanded.update(self.taxonomy_hierarchy[allergen])
        return expanded

    #to check if the food is safe for the user based on their allergens
    def evaluate_food(self, food_item: Dict, user_base_allergens: List[str]) -> Tuple[bool, str]:
      
        all_user_allergens = self._expand_user_allergens(user_base_allergens)
        
        food_tags: Set[str] = set(food_item.get("tags", []))
        food_ingredients_text: str = food_item.get("ingredients_text", "").lower()

        # Check if any of the food tags match the user's allergens
        direct_matches = food_tags.intersection(all_user_allergens)
        if direct_matches:
            return False, f"Tidak aman: Mengandung tag terlarang {list(direct_matches)}"

        # Check if any of the food ingredients text contains the user's allergens
        for allergen in all_user_allergens:
            if allergen in food_ingredients_text:
                return False, f"Tidak aman: Teks komposisi menyebutkan '{allergen}'"

        return True, "Aman dikonsumsi"


#         import numpy as np
# from  

# def balance_multi_food_portions(remaining_macros, selected_foods):
#     """
#     Finds the perfect combination of portions for foods to match target macros.
#     """
#     # Matrix A: Columns are foods, rows are P, C, F per 1 gram
#     A = np.array([
#         [f['protein']/100, f['carbs']/100, f['fat']/100] for f in selected_foods
#     ]).T
    
#     b = np.array([
#         remaining_macros['protein'], 
#         remaining_macros['carbs'], 
#         remaining_macros['fat']
#     ])
    
#     # Solve for portion weights (in grams), bounded between 0 and 500g
#     result = lsq_linear(A, b, bounds=(0, 500))
    
#     portions = {}
#     for idx, food in enumerate(selected_foods):
#         portions[food['name']] = round(result.x[idx], 1)
        
#     return portions

# # ==========================================
# # MOCK INPUT DATA
# # ==========================================
# user_remaining_macros = {
#     'protein': 25.0,  # Target P
#     'carbs': 30.0,    # Target C
#     'fat': 2.0        # Target F
# }

# mock_food_database = [
#     {
#         'name': 'Boneless Chicken Breast',
#         'protein': 31.0,  # per 100g
#         'carbs': 0.0,     # per 100g
#         'fat': 3.6        # per 100g
#     },
#     {
#         'name': 'Cooked White Rice',
#         'protein': 2.7,   # per 100g
#         'carbs': 28.0,    # per 100g
#         'fat': 0.3        # per 100g
#     }
# ]

# # Run the algorithm
# recommended_portions = balance_multi_food_portions(user_remaining_macros, mock_food_database)
# print("Recommended Portions:", recommended_portions)

