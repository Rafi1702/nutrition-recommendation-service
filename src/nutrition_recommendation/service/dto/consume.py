from pydantic import BaseModel, ConfigDict

from nutrition_recommendation.service.dto.food import FoodResponseDto
from nutrition_recommendation.storage.models.consume import MealType


class ConsumeRequestDto(BaseModel):
    user_id: int
    food_id: int
    meal_type: MealType


class ConsumeLogDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    food: FoodResponseDto
    meal_type: MealType


class ConsumeLogsResponseDto(BaseModel):
    items: list[ConsumeLogDto]


class ConsumeLogsPageResponseDto(ConsumeLogsResponseDto):
    next_cursor: int | None
    has_more: bool


class ConsumeCreatedResponseDto(BaseModel):
    message: str
    data: ConsumeLogDto
