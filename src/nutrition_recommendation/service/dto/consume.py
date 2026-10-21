from dataclasses import dataclass

from nutrition_recommendation.storage.models.consume import MealType


@dataclass
class ConsumeRequestDto:
    user_id: int
    food_id: int
    meal_type: MealType
