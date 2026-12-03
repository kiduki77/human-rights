"""Time sources. Timestamps are whole seconds since the epoch."""

import time

MINUTE = 60
HOUR = 60 * MINUTE
DAY = 24 * HOUR


class SystemClock:
    def now(self):
        return int(time.time())


class FixedClock:
    """A clock that only moves when told to. Used by tests and replays."""

    def __init__(self, start=1_700_000_000):
        self._now = int(start)

    def now(self):
        return self._now

    def advance(self, seconds):
        self._now += int(seconds)
        return self._now
