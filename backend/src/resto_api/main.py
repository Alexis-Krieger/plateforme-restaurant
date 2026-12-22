"""Point central de l'API — setup de l'application et branchement des routers.

Les routes sont découpées par domaine dans resto_api/routers/.
Ce fichier ne contient que : configuration, middlewares, gestionnaire d'erreurs, et include_router.
C'est l'orchestrateur — comme un ESB qui branche les sous-flux sans contenir de logique métier.
"""

import logging
import os
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from resto_api.logging_config import setup_logging
from resto_api.routers import health, images, orders, restaurants, search
from resto_api.search import ensure_index

setup_logging()

app = FastAPI(
    title="Resto API",
    version="0.1.0",
    root_path=os.getenv("ROOT_PATH", ""),
)
Instrumentator().instrument(app).expose(app)

logger = logging.getLogger("resto_api")

try:
    ensure_index()
except Exception:
    logger.warning("OpenSearch indisponible au démarrage — l'index sera créé au premier appel")


@app.middleware("http")
async def log_requests(request, call_next):
    start = time.time()
    response = await call_next(request)
    duration_ms = round((time.time() - start) * 1000)
    logger.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "client_ip": request.client.host,
        },
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost", "http://resto.local", "https://resto.local"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Attrape toute exception non gérée → log + réponse JSON propre."""
    logger.error("Erreur non gérée sur %s %s : %s", request.method, request.url, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erreur interne du serveur"},
    )


# Branchement des routers — chaque module gère ses propres routes
app.include_router(health.router)
app.include_router(search.router)
app.include_router(restaurants.router)
app.include_router(orders.router)
app.include_router(images.router)
