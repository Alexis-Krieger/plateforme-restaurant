import os

import pytest
from conftest import authenticate_as_client, authenticate_as_restaurateur, remove_auth


@pytest.mark.skipif(
    os.getenv("CI") == "true",
    reason="S3Mock non disponible en CI",
)
def test_upload_photo(client):
    """Un restaurateur peut uploader une photo sur un article."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto Photo", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat Test", "price": 10.0})

    response = client.post(
        "/menu-items/1/photo",
        files={"file": ("test.jpg", b"fake image data", "image/jpeg")},
    )
    assert response.status_code == 200
    data = response.json()
    assert "image_key" in data
    assert data["image_key"] == "menu/1/1/test.jpg"
    remove_auth()

@pytest.mark.skipif(
    os.getenv("CI") == "true",
    reason="S3Mock non disponible en CI",
)
def test_serve_image(client):
    """L'image uploadée est accessible via GET /images/."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto Photo", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat Test", "price": 10.0})
    client.post(
        "/menu-items/1/photo",
        files={"file": ("test.jpg", b"fake image data", "image/jpeg")},
    )

    remove_auth()
    response = client.get("/images/menu/1/1/test.jpg")
    assert response.status_code == 200
    assert response.content == b"fake image data"


def test_serve_image_not_found(client):
    """Une image inexistante retourne 404."""
    response = client.get("/images/inexistant/photo.jpg")
    assert response.status_code == 404


def test_upload_requires_restaurateur(client):
    """Un client ne peut pas uploader de photo."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    response = client.post(
        "/menu-items/1/photo",
        files={"file": ("test.jpg", b"fake image data", "image/jpeg")},
    )
    assert response.status_code == 403
    remove_auth()


def test_upload_without_auth(client):
    """Sans token, l'upload est refusé."""
    remove_auth()
    response = client.post(
        "/menu-items/1/photo",
        files={"file": ("test.jpg", b"fake image data", "image/jpeg")},
    )
    assert response.status_code == 401
