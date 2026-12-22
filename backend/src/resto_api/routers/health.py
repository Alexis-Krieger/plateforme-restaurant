"""Routes de santé — health check et métriques des dépendances."""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from prometheus_client import Gauge
from sqlalchemy import text
from sqlalchemy.orm import Session

from resto_api.database import get_db

router = APIRouter()

logger = logging.getLogger("resto_api")

try:
    health_gauge = Gauge(
        "app_dependency_up",
        "État des dépendances (1=ok, 0=ko)",
        ["dependency"],
    )
except ValueError:
    from prometheus_client import REGISTRY
    health_gauge = REGISTRY._names_to_collectors["app_dependency_up"]


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    checks = {}

    try:
        db.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
        health_gauge.labels(dependency="postgres").set(1)
    except Exception:
        checks["postgres"] = "ko"
        health_gauge.labels(dependency="postgres").set(0)

    try:
        from resto_api.cache import redis_client
        redis_client.ping()
        checks["redis"] = "ok"
        health_gauge.labels(dependency="redis").set(1)
    except Exception:
        checks["redis"] = "ko"
        health_gauge.labels(dependency="redis").set(0)

    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    code = 200 if status == "ok" else 503

    return JSONResponse(
        status_code=code,
        content={"status": status, "checks": checks},
    )
