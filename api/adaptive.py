"""Per-batch transfer tuning. Only the indexing thread adjusts the limit."""

from threading import Event
from time import monotonic

import psutil

MAX_READERS = 20
WINDOW = 40


def memory_limit() -> int:
    # Leave headroom for decoding, other applications and concurrent buffers.
    available = psutil.virtual_memory().available
    if available < 2 * 1024**3:
        return 4
    if available < 4 * 1024**3:
        return 8
    return MAX_READERS


class Adaptive:
    def __init__(self, retry_signal: Event | None = None) -> None:
        self.limit = min(12, memory_limit())
        self.trouble = retry_signal or Event()
        self.direction = 4
        self.previous = 0.0
        self.count = 0
        self.started = monotonic()

    def observe(self) -> None:
        """Probe in steps of four, favoring fewer transfers on a plateau."""
        ceiling = memory_limit()
        self.count += 1
        if self.trouble.is_set() or self.limit > ceiling:
            if self.trouble.is_set():
                self.trouble.clear()
                self.limit = max(4, self.limit // 2)
            self.limit = min(ceiling, self.limit)
            self.previous = 0.0
            self.direction = 4
        elif self.count >= WINDOW:
            rate = self.count / max(0.001, monotonic() - self.started)
            if rate < self.previous * 0.95:
                self.direction *= -1
            elif rate <= self.previous * 1.05:
                self.direction = -4
            self.previous = rate
            if self.limit == 4:
                self.direction = 4
            self.limit = min(ceiling, max(4, self.limit + self.direction))
        else:
            return
        self.count = 0
        self.started = monotonic()
