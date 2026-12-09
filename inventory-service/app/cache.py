"""
CACHING the product catalogue in Redis ("cache-aside").

The catalogue (every product + free stock) is read on EVERY order form
open, but changes much less often. Without a cache, each read runs a
SUM/GROUP BY over the whole stock table.

Cache-aside, step by step:
  READ:   1. look in Redis              -> found?  return it  (cache HIT)
          2. not there: query PostgreSQL, save the answer in Redis
             for CACHE_SECONDS, return it                     (cache MISS)
  WRITE:  after any stock change is COMMITTED, delete the cached copy
          ("invalidate"), so the next read rebuilds it fresh.

The TTL (expiry) is a safety net: even if an invalidation were missed,
the cache can never be more than CACHE_SECONDS out of date.

If Redis is down we just skip the cache and use the database - slower,
but everything still works.
"""
import json
import logging
import os

import redis


logger = logging.getLogger("cache")

CATALOGUE_KEY = "cache:inventory:catalogue"
CACHE_SECONDS = int(os.getenv("CATALOGUE_CACHE_SECONDS", "30"))

_client = None


def get_client():
    global _client
    if _client is None:
        url = os.getenv("REDIS_URL")
        if not url:
            return None
        _client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=1)
    return _client


def get_catalogue(load_from_db):
    """Returns (catalogue, was_cached)."""
    r = get_client()
    if r is not None:
        try:
            cached = r.get(CATALOGUE_KEY)
            if cached is not None:
                return json.loads(cached), True
        except redis.RedisError as error:
            logger.warning("Cache unavailable (%s) - reading database", error)
            r = None

    catalogue = load_from_db()

    if r is not None:
        try:
            r.set(CATALOGUE_KEY, json.dumps(catalogue), ex=CACHE_SECONDS)
        except redis.RedisError:
            pass
    return catalogue, False


def invalidate_catalogue() -> None:
    """Call AFTER a stock change has been committed."""
    r = get_client()
    if r is None:
        return
    try:
        r.delete(CATALOGUE_KEY)
    except redis.RedisError as error:
        logger.warning("Could not invalidate cache (%s); it expires within %ss", error, CACHE_SECONDS)
