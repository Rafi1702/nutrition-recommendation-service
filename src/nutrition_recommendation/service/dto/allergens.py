from pydantic import BaseModel, ConfigDict

from .response import CursorPageDataDto, ResponseDto


class AllergenResponseDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class AllergensDataDto(BaseModel):
    items: list[AllergenResponseDto]


class AllergensPageDataDto(CursorPageDataDto[AllergenResponseDto]):
    pass


class AllergensResponseDto(ResponseDto[AllergensDataDto]):
    data: AllergensDataDto


class AllergensPageResponseDto(ResponseDto[AllergensPageDataDto]):
    data: AllergensPageDataDto
