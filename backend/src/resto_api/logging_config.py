"""Configuration des logs structurés JSON (Phase 7).

Logs structurés = chaque ligne de log est un objet JSON avec des champs normés
(timestamp, level, name, message, + champs métier). Loki/Grafana peuvent ensuite
filtrer et agréger ces champs — impossible avec des logs texte non structurés.

setup_logging() est appelé une seule fois au démarrage (main.py ligne 32).
On redirige aussi les logs d'Uvicorn vers le même format pour avoir un seul pipeline.
"""

import logging
import sys

from pythonjsonlogger import jsonlogger


def setup_logging():
    """Configure le logging global en JSON structuré.

    StreamHandler(stdout) : écrit sur stdout (pas stderr) — Docker et Loki lisent stdout.
    propagate=False sur uvicorn.access : évite les doublons (Uvicorn a son propre handler).
    propagate=True sur uvicorn.error : les erreurs Uvicorn remontent dans notre handler JSON.
    """
    handler = logging.StreamHandler(sys.stdout)
    formatter = jsonlogger.JsonFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    logging.getLogger("uvicorn.access").handlers.clear()
    logging.getLogger("uvicorn.access").propagate = False
    logging.getLogger("uvicorn.error").handlers.clear()
    logging.getLogger("uvicorn.error").propagate = True
    root.setLevel(logging.INFO)
