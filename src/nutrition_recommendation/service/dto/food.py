from typing import Literal

from pydantic import BaseModel, ConfigDict

from .response import ResponseDto


class FoodResponseDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    carbs: float
    protein: float
    fat: float
    total_calories: int
    water: float
    group_id: int
    type_id: int


class FoodListDataDto(BaseModel):
    items: list[FoodResponseDto]
    next_cursor: int | None
    has_more: bool


class FoodListResponseDto(ResponseDto[FoodListDataDto]):
    data: FoodListDataDto


class FoodPortionRecommendationDto(BaseModel):
    food: FoodResponseDto
    portion_g: float
    estimated_calories: float
    similarity_score: float
    nutrients: "QuantifiedFoodNutrientsDto"


class QuantifiedFoodNutrientsDto(BaseModel):
    carbs_g: float
    protein_g: float
    fat_g: float
    fibre_g: float | None
    water_g: float


class MealMacroTargetsDto(BaseModel):
    carbs_g: float
    protein_g: float
    fat_g: float


class MealFoodRecommendationDto(BaseModel):
    meal_type: Literal["breakfast", "lunch", "dinner"]
    target_calories: float
    target_macros: MealMacroTargetsDto
    recommended_foods: list[FoodPortionRecommendationDto]


class FoodRecommendationDataDto(BaseModel):
    user_id: int
    meals: list[MealFoodRecommendationDto]
    next_cursor: int | None
    has_more: bool


class FoodRecommendationResponseDto(ResponseDto[FoodRecommendationDataDto]):
    data: FoodRecommendationDataDto
