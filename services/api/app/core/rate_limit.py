"""Limite de tentativas (ex.: login), com janela fixa no Redis."""

import time
from functools import lru_cache
from typing import Protocol

import redis

from app.core.config import get_settings


class RateLimiter(Protocol):
    def hit(self, key: str, window_s: int) -> int:
        """Registra uma tentativa e devolve quantas houve na janela."""
        ...

    def count(self, key: str) -> int: ...

    def reset(self, key: str) -> None: ...


class RedisRateLimiter:
    def __init__(self, client: redis.Redis) -> None:
        self._r = client

    def hit(self, key: str, window_s: int) -> int:
        pipe = self._r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_s, nx=True)
        count, _ = pipe.execute()
        return int(count)

    def count(self, key: str) -> int:
        value = self._r.get(key)
        return int(value) if value is not None else 0

    def reset(self, key: str) -> None:
        self._r.delete(key)


class MemoryRateLimiter:
    """Para testes e desenvolvimento sem Redis."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}

    def hit(self, key: str, window_s: int) -> int:
        count, expires = self._data.get(key, (0, 0.0))
        now = time.monotonic()
        if now >= expires:
            count, expires = 0, now + window_s
        self._data[key] = (count + 1, expires)
        return count + 1

    def count(self, key: str) -> int:
        count, expires = self._data.get(key, (0, 0.0))
        return count if time.monotonic() < expires else 0

    def reset(self, key: str) -> None:
        self._data.pop(key, None)


@lru_cache
def get_rate_limiter() -> RateLimiter:
    return RedisRateLimiter(redis.Redis.from_url(get_settings().redis_url))
