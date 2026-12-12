from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import wraps
from typing import ParamSpec, TypeVar

from fastapi import HTTPException, status

P = ParamSpec("P")
R = TypeVar("R")

def paginate_param(
    cursor: int | None = None,
    limit: int = 20,
) -> dict[str, int | None]:
    return {
        "cursor": cursor,
        "limit": limit,
    }


def async_error_handler(
    callback: Callable[P, Awaitable[R]],
) -> Callable[P, Awaitable[R]]:
    @wraps(callback)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await callback(*args, **kwargs)
        except HTTPException:
            raise
        except Exception as exc:
            print(f"Error in {callback.__name__}: {exc} {exc.line}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="An unexpected error occurred",
            ) from exc
        
    return wrapper


@dataclass
class ErrorResponse[R]:
    detail: R
    message: str
    code: str

    def to_dict(self) -> dict[str, str | R]:
        return {
            "message": self.message,
            "data": self.detail,
        }
