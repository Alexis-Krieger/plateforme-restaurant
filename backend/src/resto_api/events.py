"""Publication d'événements dans Kafka (Phase 10).

Kafka = bus d'événements distribué. Contrairement à RabbitMQ (messaging.py) où un message
est consommé une seule fois, un événement Kafka peut être lu par plusieurs consumers
(notification, analytics, audit…). C'est le patron publish-subscribe.

Le producer est créé une seule fois (module-level) et réutilisé — même principe que redis_client.
flush(timeout=5) force l'envoi immédiat avec un délai max de 5s (évite un blocage infini en CI).
"""

import json

from confluent_kafka import Producer

from resto_api.config import settings

# Un seul producer pour toute l'app — connexion TCP persistante vers le broker Kafka
producer = Producer({"bootstrap.servers": settings.kafka_bootstrap_servers})


def publish_event(topic: str, key: str, event: dict) -> None:
    """Publie un événement dans un topic Kafka.

    topic = canal de distribution (ex: "order-events")
    key = clé de partitionnement (les événements d'un même restaurant vont dans la même partition)
    """
    producer.produce(
        topic=topic,
        key=key,
        value=json.dumps(event),
    )
    # flush force l'envoi — sans ça, le message reste dans un buffer interne
    producer.flush(timeout=5)
