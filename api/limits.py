"""Simple request limits, held in memory. With several servers this would move to Redis."""

import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request


class Limiter:
    def __init__(self, per_client: int, window: int, total: int | None = None):
        self.per_client, self.window, self.total = per_client, window, total
        self.hits: dict[str, deque] = {}
        self.lock = threading.Lock()

    def check(self, client: str) -> None:
        now = time.monotonic()
        with self.lock:
            for key in list(self.hits):  # forget old hits, so memory does not grow forever
                while self.hits[key] and self.hits[key][0] <= now - self.window:
                    self.hits[key].popleft()
                if not self.hits[key]:
                    del self.hits[key]
            if self.total and sum(map(len, self.hits.values())) >= self.total:
                raise HTTPException(429, "The assistant has reached its limit for now. Please try later.")
            mine = self.hits.setdefault(client, deque())
            if len(mine) >= self.per_client:
                raise HTTPException(429, "Too many requests. Please wait a little.")
            mine.append(now)


def client_ip(request: Request) -> str:
    # Behind a proxy, the last address is the one the proxy itself saw. Earlier ones can be faked.
    if os.environ.get("BEHIND_PROXY") == "1" and "x-forwarded-for" in request.headers:
        return request.headers["x-forwarded-for"].split(",")[-1].strip()
    return request.client.host if request.client else "unknown"
