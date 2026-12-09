"""
RATE LIMITING with Redis - "only N tries per time window".

Why: without limits, an attacker can try thousands of passwords per
minute against the login page (brute force), or a bot can create
thousands of accounts/orders. With limits, they get
HTTP 429 Too Many Requests  (+ a Retry-After header saying how long to wait).

HOW IT WORKS (a counter with an expiry):
   key = "ratelimit:login:<ip>:<email>"
   INCR key        -> 1, 2, 3 ... (atomic, so parallel requests count correctly)
   EXPIRE key 900  -> Redis deletes the counter after the window
   counter > limit -> refuse
Because the counter lives in Redis (not in one server's memory), the limit
still holds if we run several copies of the service.

FAIL OPEN: if Redis is down we LET REQUESTS THROUGH (and log a warning).
Being briefly unprotected is better than nobody being able to log in.
(A bank might choose "fail closed" instead - it's a trade-off.)
"""
import logging
import os

import redis
from fastapi import HTTPException, Request


logger = logging.getLogger("rate-limit")

_client = None


def get_client():
    """Redis connection, or None if REDIS_URL isn't set (limits switched off)."""
    global _client
    if _client is None:
        url = os.getenv("REDIS_URL")
        if not url:
            return None
        _client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=1)
    return _client


def client_ip(request: Request) -> str:
    # Note: behind a proxy/load balancer you'd read X-Forwarded-For instead,
    # but only if you trust that proxy - otherwise anyone can fake it.
    return request.client.host if request.client else "unknown"


def _key(name: str, identity: str) -> str:
    return f"ratelimit:{name}:{identity.lower()}"


def _too_many(retry_after: int, message: str) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail=message,
        headers={"Retry-After": str(max(retry_after, 1))},
    )


def hit(name: str, identity: str, limit: int, window_seconds: int,
        message: str = "Too many requests, please slow down") -> None:
    """Count this request; raise 429 if it's over the limit for the window."""
    r = get_client()
    if r is None:
        return
    key = _key(name, identity)
    try:
        pipe = r.pipeline()                     # both commands in one round trip
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)   # start the window on the 1st hit
        pipe.ttl(key)
        count, _, ttl = pipe.execute()
    except redis.RedisError as error:
        logger.warning("Rate limiter unavailable (%s) - allowing request", error)
        return
    if count > limit:
        raise _too_many(ttl, message)


def check_blocked(name: str, identity: str, limit: int,
                  message: str = "Too many attempts, please try again later") -> None:
    """Raise 429 if the counter is already at the limit (does NOT count this request)."""
    r = get_client()
    if r is None:
        return
    key = _key(name, identity)
    try:
        count = int(r.get(key) or 0)
        ttl = r.ttl(key) if count >= limit else 0
    except redis.RedisError as error:
        logger.warning("Rate limiter unavailable (%s) - allowing request", error)
        return
    if count >= limit:
        raise _too_many(ttl, message)


def record_failure(name: str, identity: str, window_seconds: int) -> None:
    """Add one failed attempt (e.g. wrong password)."""
    r = get_client()
    if r is None:
        return
    key = _key(name, identity)
    try:
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)
        pipe.execute()
    except redis.RedisError as error:
        logger.warning("Rate limiter unavailable (%s)", error)


def reset(name: str, identity: str) -> None:
    """Clear the counter (e.g. after a successful login)."""
    r = get_client()
    if r is None:
        return
    try:
        r.delete(_key(name, identity))
    except redis.RedisError:
        pass
