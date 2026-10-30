import asyncio
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from typing import Callable, ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

_process_pool = ProcessPoolExecutor(max_workers=1)


async def run_cpu_bound(
    function: Callable[P, R], /, *args: P.args, **kwargs: P.kwargs
) -> R:
    """Run a picklable CPU-bound function on the dedicated worker process."""
    loop = asyncio.get_running_loop()
    task = partial(function, *args, **kwargs)
    return await loop.run_in_executor(_process_pool, task)
