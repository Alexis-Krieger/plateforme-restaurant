"""Connexion PostgreSQL — engine, session et injection de dépendance.

Engine = pool de connexions TCP vers PostgreSQL (un seul pour toute l'app).
SessionLocal = fabrique de sessions (une session par requête API).
get_db() = générateur qui prête une session à une route et la ferme après.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from resto_api.config import settings

# Engine = le connecteur vers PostgreSQL
# Il gère un pool de connexions (réutilisation, pas de reconnexion à chaque requête)
engine = create_engine(settings.database_url, echo=False)

# Fabrique de sessions — chaque requête API aura sa propre session
SessionLocal = sessionmaker(bind=engine)


# Classe mère de tous les modèles SQLAlchemy
# Chaque table du projet héritera de Base
class Base(DeclarativeBase):
    pass


def get_db():
    """Injecte une session DB dans une route FastAPI, et la ferme après.

    Utilisé avec Depends(get_db) dans les routes.
    Le yield garantit que la session est fermée même en cas d'erreur.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

