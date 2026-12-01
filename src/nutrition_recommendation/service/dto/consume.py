from datetime import UTC, date, datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from nutrition_recommendation.service.dto.food import FoodResponseDto
from nutrition_recommendation.storage.models.consume import MealType

from .response import CursorPageDataDto, ResponseDto


def _normalize_consumed_at_date(value: object) -> object:
    if not isinstance(value, datetime):
        return value
    consumed_at = (
        value.replace(tzinfo=UTC)
        if value.tzinfo is None
        else value.astimezone(UTC)
    )
    return consumed_at.date()


class ConsumeMealRequestDto(BaseModel):
    food_ids: list[int]
    meal_type: MealType


class ConsumeRequestDto(BaseModel):
    meals: list[ConsumeMealRequestDto] = Field(min_length=1)
    portion_g: float = Field(default=100.0, gt=0)
    consumed_at: str = Field(
        default_factory=lambda: datetime.now(UTC).date().isoformat(),
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )

    @model_validator(mode="after")
    def validate_meals(self) -> "ConsumeRequestDto":
        meal_types = [meal.meal_type for meal in self.meals]
        if len(meal_types) != len(set(meal_types)):
            raise ValueError("meals must not contain duplicate meal types")
        return self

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
    food: FoodResponseDto
    portion_g: float
    consumed_at: date | None

    @field_validator("consumed_at", mode="before")
    @classmethod
    def normalize_consumed_at(cls, value: object) -> object:
        return _normalize_consumed_at_date(value)


class ConsumeMealLogsDto(BaseModel):
    meal_type: Literal["breakfast", "lunch", "dinner"]
    consumes: list[ConsumeLogDto]


class ConsumeDateLogDto(BaseModel):
    id: int
    meal_type: Literal["breakfast", "lunch", "dinner"]
    food: FoodResponseDto
    portion_g: float
    consumed_at: date | None

    @field_validator("consumed_at", mode="before")
    @classmethod
    def normalize_consumed_at(cls, value: object) -> object:
        return _normalize_consumed_at_date(value)


class ConsumeDateLogsDto(BaseModel):
    consumed_at: date | None
    consumes: list[ConsumeDateLogDto]


class ConsumeLogsDataDto(BaseModel):
    items: list[ConsumeMealLogsDto]


class ConsumeLogsPageDataDto(CursorPageDataDto[ConsumeMealLogsDto]):
    pass


class ConsumeLogsPersonalPageDataDto(BaseModel):
    items: list[ConsumeMealLogsDto | ConsumeDateLogsDto]
    next_cursor: str | None
    has_more: bool


class ConsumeLogsResponseDto(ResponseDto[ConsumeLogsDataDto]):
    data: ConsumeLogsDataDto


class ConsumeLogsPageResponseDto(ResponseDto[ConsumeLogsPageDataDto]):
    data: ConsumeLogsPageDataDto


class ConsumeLogsPersonalPageResponseDto(
    ResponseDto[ConsumeLogsPersonalPageDataDto]
):
    data: ConsumeLogsPersonalPageDataDto


class ConsumeLogsDeleteRequestDto(BaseModel):
    ids: list[int] = Field(min_length=1)


class ConsumeLogsDeleteDataDto(BaseModel):
    deleted_ids: list[int]


class ConsumeLogsDeleteResponseDto(ResponseDto[ConsumeLogsDeleteDataDto]):
    data: ConsumeLogsDeleteDataDto


class NutrientIntakeDto(BaseModel):
    carbs: float
    protein: float
    fat: float
    fibre: float
    total_calories: float
    water: float


class DailyNutrientIntakeDto(BaseModel):
    date: date
    consumed: bool
    nutrients: NutrientIntakeDto


class MonthlyConsumptionAnalyticsDataDto(BaseModel):
    user_id: int
    year: int
    month: int
    days_in_month: int
    days_logged: int
    consistency_percentage: float
    monthly_totals: NutrientIntakeDto
    daily_intake: list[DailyNutrientIntakeDto]


class MonthlyConsumptionAnalyticsResponseDto(
    ResponseDto[MonthlyConsumptionAnalyticsDataDto]
):
    data: MonthlyConsumptionAnalyticsDataDto


class ConsumeCreatedResponseDto(ResponseDto[ConsumeLogDto]):
    data: ConsumeLogDto
