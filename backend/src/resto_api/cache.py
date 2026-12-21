"""Cache Redis — stocke les réponses fréquentes en mémoire.

Principe cache-aside :
1. GET → chercher dans Redis → si trouvé (hit), retourner directement
2. Si absent (miss) → requête PostgreSQL → stocker dans Redis → retourner
3. POST/PATCH/DELETE → invalider (supprimer) les entrées concernées

Analogie intégration : cache de référentiel avec TTL (durée de validité).
"""

import json
import logging

import pybreaker
import redis
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from resto_api.config import settings

logger = logging.getLogger("resto_api.cache")

redis_client = redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_timeout=2,
    socket_connect_timeout=2,
)

DEFAULT_TTL = 300

redis_breaker = pybreaker.CircuitBreaker(
    fail_max=2,
    reset_timeout=30,
    name="redis",
)


@redis_breaker
@retry(
    retry=retry_if_exception_type((redis.ConnectionError, redis.TimeoutError)),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=0.5, max=4),
    reraise=True,
)
def _cache_get(key: str) -> dict | list | None:
    data = redis_client.get(key)
    if data is None:
        return None
    return json.loads(data)


@redis_breaker
@retry(
    retry=retry_if_exception_type((redis.ConnectionError, redis.TimeoutError)),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=0.5, max=4),
    reraise=True,
)
def _cache_set(key: str, value: dict | list, ttl: int = DEFAULT_TTL) -> None:
    redis_client.set(key, json.dumps(value, default=str), ex=ttl)


@redis_breaker
@retry(
    retry=retry_if_exception_type((redis.ConnectionError, redis.TimeoutError)),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=0.5, max=4),
    reraise=True,
)
def _cache_delete(pattern: str) -> None:
    keys = redis_client.keys(pattern)
    if keys:
        redis_client.delete(*keys)


def cache_get(key: str) -> dict | list | None:
    """Lit une valeur du cache. Retourne None si absente, expirée ou indisponible."""
    try:
        return _cache_get(key)
    except (redis.ConnectionError, redis.TimeoutError, pybreaker.CircuitBreakerError):
        logger.warning("Cache indisponible (lecture %s)", key)
        return None


def cache_set(key: str, value: dict | list, ttl: int = DEFAULT_TTL) -> None:
    """Écrit une valeur dans le cache avec un TTL."""
    try:
        _cache_set(key, value, ttl)
    except (redis.ConnectionError, redis.TimeoutError, pybreaker.CircuitBreakerError):
        logger.warning("Cache indisponible (écriture %s)", key)


def cache_delete(pattern: str) -> None:
    """Supprime les clés correspondant au pattern (invalidation)."""
    try:
        _cache_delete(pattern)
    except (redis.ConnectionError, redis.TimeoutError, pybreaker.CircuitBreakerError):
        logger.warning("Cache indisponible (invalidation %s)", pattern)
