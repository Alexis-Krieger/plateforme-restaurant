"""Worker d'analytique Kafka — trace les commandes pour analyse (Phase 10).

Deuxième consumer du topic "order-events" (le premier est notification_worker.py).
Kafka permet à plusieurs consumers avec des group.id différents de lire le même flux
indépendamment — chacun a son propre offset. C'est la force du publish-subscribe.

Ce worker illustre le découplage : l'API publie un événement sans savoir qui le lit.
En production, ce worker écrirait dans un data warehouse (BigQuery, ClickHouse…)
plutôt que de simplement afficher dans le terminal.
"""

import json

from confluent_kafka import Consumer

from resto_api.config import settings


def main():
    """Boucle de consommation Kafka — affiche les commandes pour analyse."""
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap_servers,
        # group.id différent de notification-service → lit le même flux indépendamment
        "group.id": "analytics-service",
        "auto.offset.reset": "earliest",
    })

    consumer.subscribe(["order-events"])
    print("[analytics] En attente d'événements... (Ctrl+C pour quitter)")

    try:
        while True:
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                print(f"[analytics] Erreur : {msg.error()}")
                continue

            event = json.loads(msg.value())
            if event.get("type") == "order_created":
                print(
                    f"[analytics] Commande #{event['order_id']} — "
                    f"Restaurant {event['restaurant_id']} — "
                    f"Total : {event['total']} € — "
                    f"Client : {event['customer_name']}"
                )
    except KeyboardInterrupt:
        pass
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
