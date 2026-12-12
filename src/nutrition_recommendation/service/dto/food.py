from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .response import CursorPageDataDto, ResponseDto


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
    high_sugar: bool
    total_calories: int
    water: float
    group_id: int
    type_id: int


class FoodListDataDto(CursorPageDataDto[FoodResponseDto]):
    pass


class FoodListResponseDto(ResponseDto[FoodListDataDto]):
    data: FoodListDataDto


class FoodPortionRecommendationDto(BaseModel):
    meal_type: Literal["breakfast", "lunch", "dinner"]
    food: FoodResponseDto
    portion_g: float
    estimated_calories: float
    similarity_score: float
    nutrients: FoodNutrientsDto = Field(
        description="Nutrient quantities in the recommended portion."
    )


class FoodRecommendationDataDto(BaseModel):
    user_id: int
    items: list[FoodPortionRecommendationDto]


class FoodRecommendationResponseDto(ResponseDto[FoodRecommendationDataDto]):
    data: FoodRecommendationDataDto
