import json

from confluent_kafka import Consumer

from resto_api.config import settings


def main():
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap_servers,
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
