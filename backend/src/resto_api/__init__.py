"""Point d'entrée de l'application — lance le serveur Uvicorn.

Appelé par 'uv run resto-api' (lien défini dans pyproject.toml [project.scripts]).
En local : écoute sur 127.0.0.1 (machine uniquement).
En Docker : UVICORN_HOST=0.0.0.0 ouvre l'écoute au réseau du conteneur.
"""


def main():
    # Imports dans la fonction pour éviter de charger Uvicorn
    # quand on importe le package sans lancer le serveur (ex: tests)
    import os

    import uvicorn

    host = os.getenv("UVICORN_HOST", "127.0.0.1")
    uvicorn.run(
        # Chemin Python vers l'objet FastAPI (variable app dans main.py)
        "resto_api.main:app",
        host=host,
        port=8000,
        # Redémarrage auto quand un .py change (dev uniquement)
        reload=True,
        # Empêche Uvicorn d'écraser notre config de logs JSON (Phase 14)
        log_config=None,
    )