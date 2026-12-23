"""Fire-and-forget work that should not delay a response (e.g. saving a chat log)."""

import asyncio
from collections.abc import Coroutine

# asyncio keeps only a weak reference to tasks, so a task nobody holds can be
# garbage-collected before it finishes. This set holds them until they are done.
_background_tasks: set[asyncio.Task] = set()


def run_in_background(coro: Coroutine) -> None:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
