def main():
    """Point d'entrée du script 'uv run resto-api' (défini dans pyproject.toml)."""
    import os

    import uvicorn

    host = os.getenv("UVICORN_HOST", "127.0.0.1")
    uvicorn.run(
        "resto_api.main:app",
        host=host,
        port=8000,
        reload=True,
        log_config=None,
    )