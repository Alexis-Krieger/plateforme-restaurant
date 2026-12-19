import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from resto_api.auth import get_current_user
from resto_api.cache import redis_client
from resto_api.database import Base, get_db
from resto_api.main import app

# URL de la base de test — séparée de la base de dev
TEST_DATABASE_URL = (
    "postgresql+psycopg://resto_app:resto_dev_2026@localhost:5432/resto_db_test"
)

# Engine et session dédiés aux tests
engine_test = create_engine(TEST_DATABASE_URL)
SessionTest = sessionmaker(bind=engine_test)


# Faux utilisateurs — simulent les payloads JWT sans appeler Keycloak
FAKE_CLIENT = {
    "sub": "test-client-uuid",
    "preferred_username": "testclient",
    "email": "testclient@test.com",
    "realm_access": {"roles": ["client"]},
}

FAKE_RESTAURATEUR = {
    "sub": "test-restaurateur-uuid",
    "preferred_username": "testrestaurateur",
    "email": "testrestaurateur@test.com",
    "realm_access": {"roles": ["restaurateur"]},
}


def authenticate_as_client():
    """Simule un utilisateur avec le rôle client pour les prochains appels."""
    app.dependency_overrides[get_current_user] = lambda: FAKE_CLIENT


def authenticate_as_restaurateur():
    """Simule un utilisateur avec le rôle restaurateur pour les prochains appels."""
    app.dependency_overrides[get_current_user] = lambda: FAKE_RESTAURATEUR


def remove_auth():
    """Supprime l'authentification — simule un appel sans token."""
    app.dependency_overrides.pop(get_current_user, None)


def _get_test_db():
    db = SessionTest()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def setup_database():
    """Recrée toutes les tables et vide le cache avant chaque test."""
    Base.metadata.create_all(bind=engine_test)
    redis_client.flushdb()
    yield
    Base.metadata.drop_all(bind=engine_test)
    redis_client.flushdb()


@pytest.fixture
def client():
    """Client HTTP de test — utiliser avec authenticate_as_* pour changer le rôle."""
    app.dependency_overrides[get_db] = _get_test_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()