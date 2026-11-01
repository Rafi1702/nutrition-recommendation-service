from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from nutrition_recommendation.service.dto.food import FoodResponseDto
from nutrition_recommendation.storage.models.consume import MealType

from .response import ResponseDto


class ConsumeRequestDto(BaseModel):
    user_id: int
    food_id: int
    meal_type: MealType
    portion_g: float = Field(default=100.0, gt=0)


class ConsumeLogDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    food: FoodResponseDto
    meal_type: MealType
    portion_g: float
    consumed_at: datetime | None


class ConsumeLogsDataDto(BaseModel):
    items: list[ConsumeLogDto]


class ConsumeLogsPageDataDto(ConsumeLogsDataDto):
    next_cursor: int | None
    has_more: bool


class ConsumeLogsResponseDto(ResponseDto[ConsumeLogsDataDto]):
    data: ConsumeLogsDataDto


class ConsumeLogsPageResponseDto(ResponseDto[ConsumeLogsPageDataDto]):
    data: ConsumeLogsPageDataDto


class ConsumeCreatedResponseDto(ResponseDto[ConsumeLogDto]):
    data: ConsumeLogDto
