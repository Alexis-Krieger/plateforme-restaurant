import json

from confluent_kafka import Producer

from resto_api.config import settings

producer = Producer({"bootstrap.servers": settings.kafka_bootstrap_servers})


def publish_event(topic: str, key: str, event: dict) -> None:
    """Publie un événement dans un topic Kafka."""
    producer.produce(
        topic=topic,
        key=key,
        value=json.dumps(event),
    )
    producer.flush(timeout=5)
