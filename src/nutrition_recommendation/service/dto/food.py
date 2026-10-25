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
