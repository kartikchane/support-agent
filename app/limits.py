"""A small request limit, so one visitor cannot run up the AI bill or guess PINs."""
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException


class RateLimit:
    def __init__(self, count: int, seconds: int):
        self.count, self.seconds = count, seconds
        self.seen: dict[str, deque] = defaultdict(deque)
        self.lock = Lock()

    def check(self, key: str) -> None:
        current = time.monotonic()
        with self.lock:
            if len(self.seen) > 10_000:  # forget quiet visitors
                self.seen = defaultdict(deque, {
                    k: v for k, v in self.seen.items() if v and current - v[-1] < self.seconds})
            times = self.seen[key]
            while times and current - times[0] >= self.seconds:
                times.popleft()
            if len(times) >= self.count:
                raise HTTPException(429, "Too many requests. Please wait a minute.")
            times.append(current)
