
from dataclasses import dataclass


@dataclass
class FoodResponsesDto:
    id: int
    name: str
    carbs: float
    protein: float
    fat: float
    total_calories: float
    water: float
    group_id: int
    type_id: int
