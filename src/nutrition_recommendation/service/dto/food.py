from typing import Literal

from pydantic import BaseModel, ConfigDict

from .response import CursorPageDataDto, ResponseDto


class FoodResponseDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    carbs: float
    protein: float
    fat: float
    high_sugar: bool
    total_calories: int
    water: float
    group_id: int
    type_id: int


class FoodListDataDto(CursorPageDataDto[FoodResponseDto]):
    pass


class FoodListResponseDto(ResponseDto[FoodListDataDto]):
    data: FoodListDataDto


class FoodRecommendationItemDto(BaseModel):
    meal_type: Literal["breakfast", "lunch", "dinner"]
    food: FoodResponseDto
    similarity_score: float


class FoodRecommendationDataDto(BaseModel):
    breakfast: list[FoodRecommendationItemDto]
    lunch: list[FoodRecommendationItemDto]
    dinner: list[FoodRecommendationItemDto]


class FoodRecommendationResponseDto(ResponseDto[FoodRecommendationDataDto]):
    data: FoodRecommendationDataDto
