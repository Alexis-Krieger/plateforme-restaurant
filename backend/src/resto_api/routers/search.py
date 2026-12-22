"""Route de recherche — recherche full-text via OpenSearch."""

from fastapi import APIRouter, Depends, HTTPException

from resto_api.auth import get_current_user
from resto_api.search import search_restaurants

router = APIRouter()


@router.get("/search")
def search(q: str, user: dict = Depends(get_current_user)):
    """Recherche des restaurants par texte (nom, adresse, plats)."""
    try:
        return search_restaurants(q)
    except Exception:
        raise HTTPException(status_code=503, detail="Recherche indisponible")
