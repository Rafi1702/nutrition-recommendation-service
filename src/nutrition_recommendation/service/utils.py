from collections.abc import Awaitable, Callable
from functools import wraps
from typing import ParamSpec, TypeVar

from fastapi import HTTPException, status

P = ParamSpec("P")
R = TypeVar("R")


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
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="An unexpected error occurred",
            ) from exc

    return wrapper