"""Planificateur de tâches périodiques — cron interne (Phase 14).

APScheduler exécute des fonctions selon un planning (cron ou intervalle).
Ce processus tourne à côté de l'API, dans un conteneur ou terminal dédié.

Deux jobs planifiés :
- purge_old_orders : supprime les commandes livrées de plus de 30 jours (hygiène de base)
- reindex_all : reconstruit l'index OpenSearch depuis PostgreSQL (rattrapage de désync)

En intégration, c'est un ordonnanceur de batch — l'équivalent d'un cron Unix
ou d'un scheduler Talend/Control-M.
"""

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.blocking import BlockingScheduler
from sqlalchemy import delete

from resto_api.database import SessionLocal
from resto_api.models import Order
from resto_api.reindex import reindex_all

logger = logging.getLogger("resto_api.scheduler")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)


def purge_old_orders():
    """Supprime les commandes livrées de plus de 30 jours.

    Ouvre sa propre session DB (pas d'injection FastAPI ici, c'est un batch).
    Le finally garantit la fermeture même si la requête échoue.
    """
    db = SessionLocal()
    try:
        cutoff = datetime.utcnow() - timedelta(days=30)
        result = db.execute(
            delete(Order).where(
                Order.status == "delivered",
                Order.created_at < cutoff,
            )
        )
        db.commit()
        count = result.rowcount
        if count > 0:
            logger.info("Purge : %d commandes supprimées (avant %s)", count, cutoff.date())
        else:
            logger.info("Purge : aucune commande à supprimer")
    finally:
        db.close()


def main():
    """Démarre le scheduler — boucle infinie, s'arrête sur Ctrl+C."""
    scheduler = BlockingScheduler()

    scheduler.add_job(purge_old_orders, "cron", hour=3, minute=0, id="purge_orders")
    scheduler.add_job(reindex_all, "interval", hours=6, id="reindex_opensearch")

    logger.info("[scheduler] Démarré — jobs planifiés :")
    for job in scheduler.get_jobs():
        logger.info("  - %s", job.id)
    try:
        scheduler.start()
    except KeyboardInterrupt:
        scheduler.shutdown()
        logger.info("[scheduler] Arrêté")


if __name__ == "__main__":
    main()
