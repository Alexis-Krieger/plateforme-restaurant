"""Configuration centralisée — registre de paramètres de l'application.

Tous les modules (cache, database, auth…) importent `settings` depuis ici.
Ordre de priorité : OpenBao (Phase 13) > variable d'env (Docker) > valeur par défaut (dev local).
BaseSettings lit automatiquement les variables d'environnement du même nom (ex: DATABASE_URL).
"""

import hvac
from pydantic_settings import BaseSettings


def _read_vault_secret(path: str, key: str) -> str | None:
    """Lit un secret depuis OpenBao/Vault. Retourne None si indisponible."""
    import os
    addr = os.getenv("BAO_ADDR")
    token = os.getenv("BAO_TOKEN")
    # Pas d'OpenBao en local ni en CI → on utilise les valeurs par défaut
    if not addr or not token:
        return None
    try:
        client = hvac.Client(url=addr, token=token)
        # API KV v2 : lit le secret au chemin donné (ex: "resto/database")
        result = client.secrets.kv.v2.read_secret_version(path=path)
        return result["data"]["data"][key]
    except Exception:
        return None


class Settings(BaseSettings):
    # Valeurs par défaut = dev local. En Docker, les env vars les remplacent.
    database_url: str = (
        "postgresql+psycopg://resto_app:resto_dev_2026@localhost:5432/resto_db"
    )
    keycloak_url: str = "http://localhost:8080/realms/resto"
    redis_url: str = "redis://localhost:6379/0"
    s3_url: str = "http://localhost:9090"
    s3_bucket: str = "resto-images"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    kafka_bootstrap_servers: str = "localhost:9092"
    opensearch_url: str = "http://localhost:9200"


def _build_settings() -> Settings:
    """Construit les Settings en surchargeant le mot de passe DB depuis OpenBao."""
    settings = Settings()
    password = _read_vault_secret("resto/database", "password")
    if password:
        username = _read_vault_secret("resto/database", "username") or "resto_app"
        # Reconstruit l'URL avec le mot de passe d'OpenBao (garde host/port/db)
        settings.database_url = (
            f"postgresql+psycopg://{username}:{password}"
            f"@{settings.database_url.split('@')[1]}"
        )
    return settings


# Singleton — créé une seule fois à l'import, partagé par tous les modules
settings = _build_settings()