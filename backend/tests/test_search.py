from unittest.mock import patch


def test_search_returns_results(client):
    """La recherche retourne des résultats pour un terme valide."""
    from conftest import authenticate_as_client

    authenticate_as_client()

    mock_results = [
        {"id": 1, "score": 0.5, "name": "Chez Luigi", "address": "12 rue", "menu_items": "pizza"}
    ]

    with patch("resto_api.routers.search.search_restaurants", return_value=mock_results):
        response = client.get("/search?q=pizza")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "Chez Luigi"


def test_search_requires_auth(client):
    """La recherche exige une authentification."""
    from conftest import remove_auth

    remove_auth()
    response = client.get("/search?q=pizza")
    assert response.status_code == 401
