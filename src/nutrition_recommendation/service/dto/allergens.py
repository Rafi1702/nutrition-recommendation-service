from pydantic import BaseModel, ConfigDict

from .response import ResponseDto


class AllergenResponseDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class AllergensDataDto(BaseModel):
    items: list[AllergenResponseDto]


class AllergensPageDataDto(AllergensDataDto):
    next_cursor: int | None
    has_more: bool


class AllergensResponseDto(ResponseDto[AllergensDataDto]):
    data: AllergensDataDto


class AllergensPageResponseDto(ResponseDto[AllergensPageDataDto]):
    data: AllergensPageDataDto
