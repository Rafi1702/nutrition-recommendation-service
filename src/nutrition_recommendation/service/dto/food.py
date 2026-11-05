from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .response import ResponseDto


class FoodNutrientsDto(BaseModel):
    carbs: float
    protein: float
    fat: float
    fibre: float | None
    water: float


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
    nutrients: FoodNutrientsDto = Field(
        description="Nutrient quantities in the recommended portion."
    )


class MealMacroTargetsDto(BaseModel):
    carbs: float
    protein: float
    fat: float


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
