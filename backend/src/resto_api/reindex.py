from resto_api.database import SessionLocal
from resto_api.models import MenuItem, Restaurant
from resto_api.search import ensure_index, index_restaurant


def reindex_all() -> None:
    """Réindexe tous les restaurants depuis PostgreSQL."""
    ensure_index()
    db = SessionLocal()
    try:
        restaurants = db.query(Restaurant).all()
        for resto in restaurants:
            menu_items = db.query(MenuItem).filter(MenuItem.restaurant_id == resto.id).all()
            item_names = [item.name for item in menu_items]
            index_restaurant(resto.id, resto.name, resto.address, item_names)
            print(f"  Indexé : {resto.name} ({len(item_names)} plats)")
        print(f"[reindex] {len(restaurants)} restaurants indexés")
    finally:
        db.close()


if __name__ == "__main__":
    reindex_all()
