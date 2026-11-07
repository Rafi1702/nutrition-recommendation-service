from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from nutrition_recommendation.service.dto.food import FoodResponseDto
from nutrition_recommendation.storage.models.consume import MealType

from .response import CursorPageDataDto, ResponseDto


class ConsumeRequestDto(BaseModel):
    food_ids: list[int]
    meal_type: MealType
    portion_g: float = Field(default=100.0, gt=0)
    consumed_at: str = Field(
        default_factory=lambda: datetime.now(UTC).date().isoformat(),
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )

    @field_validator("consumed_at")
    @classmethod
    def validate_consumed_at_date(cls, value: str) -> str:
        parsed_date = date.fromisoformat(value)
        if parsed_date.isoformat() != value:
            raise ValueError("consumed_at must be a date in YYYY-MM-DD format")
        return value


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


class ConsumeLogsPageDataDto(CursorPageDataDto[ConsumeLogDto]):
    pass


class ConsumeLogsResponseDto(ResponseDto[ConsumeLogsDataDto]):
    data: ConsumeLogsDataDto


class ConsumeLogsPageResponseDto(ResponseDto[ConsumeLogsPageDataDto]):
    data: ConsumeLogsPageDataDto


class ConsumeCreatedResponseDto(ResponseDto[ConsumeLogDto]):
    data: ConsumeLogDto
