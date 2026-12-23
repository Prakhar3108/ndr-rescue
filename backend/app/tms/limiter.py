"""Rate limiting per TMS key.

A sliding 60-second window is safe whatever way the server counts its minute. Background work
(polling) gets a smaller share, so a customer's confirmation never queues behind the NDR feed.
"""

import asyncio
import time
from collections import deque


class RateLimiter:
    WINDOW = 60.0

    def __init__(self, per_minute: int, background_per_minute: int, clock=time.monotonic, sleep=asyncio.sleep):
        self.per_minute = per_minute
        self.background_per_minute = background_per_minute
        self._clock, self._sleep = clock, sleep
        self._calls: deque[tuple[float, bool]] = deque()
        self._paused_until = 0.0

    def pause(self, seconds: float) -> None:
        """The server said Retry-After: nobody on this key may call until then."""
        self._paused_until = max(self._paused_until, self._clock() + seconds)

    def _wait_needed(self, background: bool) -> float:
        now = self._clock()
        while self._calls and self._calls[0][0] <= now - self.WINDOW:
            self._calls.popleft()
        wait = self._paused_until - now
        if len(self._calls) >= self.per_minute:
            wait = max(wait, self._calls[0][0] + self.WINDOW - now)
        if background:
            mine = [t for t, bg in self._calls if bg]
            if len(mine) >= self.background_per_minute:
                wait = max(wait, mine[0] + self.WINDOW - now)
        return max(wait, 0.0)

    async def acquire(self, background: bool = False, deadline: float | None = None) -> bool:
        """Take one call. Returns False if that is not possible before the deadline."""
        while True:
            wait = self._wait_needed(background)
            if wait <= 0:
                self._calls.append((self._clock(), background))
                return True
            if deadline is not None and self._clock() + wait > deadline:
                return False
            await self._sleep(wait + 0.05)
