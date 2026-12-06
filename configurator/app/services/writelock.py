"""One configuration write at a time. Each write loads the configuration, may wait on LiteLLM or OpenRouter,
then saves it whole; two at once would let the later save undo the earlier one. One lock per event loop,
since an asyncio.Lock belongs to the loop it first waited on."""

import asyncio
import functools
import weakref

_locks: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock]" = weakref.WeakKeyDictionary()


def write_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    if loop not in _locks:
        _locks[loop] = asyncio.Lock()
    return _locks[loop]


def writes(fn):
    """For a service function that saves the configuration: runs it under the write lock."""
    @functools.wraps(fn)
    async def locked(*args, **kwargs):
        async with write_lock():
            return await fn(*args, **kwargs)
    return locked
