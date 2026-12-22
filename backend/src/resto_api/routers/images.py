"""Routes images — upload de photos et proxy S3."""

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from resto_api.auth import require_role
from resto_api.cache import cache_delete
from resto_api.database import get_db
from resto_api.models import MenuItem
from resto_api.storage import get_file, upload_file

router = APIRouter()


@router.post("/menu-items/{item_id}/photo")
def upload_menu_item_photo(
    item_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role("restaurateur")),
):
    """Upload une photo pour un article du menu."""
    item = db.query(MenuItem).filter(MenuItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Article non trouvé")

    key = f"menu/{item.restaurant_id}/{item_id}/{file.filename}"

    data = file.file.read()
    upload_file(key, data, file.content_type)

    item.image_key = key
    db.commit()
    cache_delete(f"menu:{item.restaurant_id}")
    return {"image_key": key}


@router.get("/images/{path:path}")
def serve_image(path: str):
    """Sert une image depuis S3 — proxy transparent."""
    try:
        data, content_type = get_file(path)
    except Exception:
        raise HTTPException(status_code=404, detail="Image non trouvée")
    return Response(content=data, media_type=content_type)
