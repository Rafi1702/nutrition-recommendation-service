from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ResponseDto(BaseModel, Generic[T]):
    message: str
    data: T | None = None


class CursorPageDataDto(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: int | None
    has_more: bool
