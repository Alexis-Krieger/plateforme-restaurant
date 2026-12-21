import json

import pika

from resto_api.config import settings


def get_connection():
    """Ouvre une connexion AMQP vers RabbitMQ."""
    params = pika.URLParameters(settings.rabbitmq_url)
    params.connection_attempts = 1
    params.socket_timeout = 5
    return pika.BlockingConnection(params)


def publish_message(queue: str, message: dict) -> None:
    """Publie un message JSON dans une queue."""
    connection = get_connection()
    channel = connection.channel()

    # Déclare la queue (créée si elle n'existe pas, idempotent)
    channel.queue_declare(queue=queue, durable=True)

    channel.basic_publish(
        exchange="",
        routing_key=queue,
        body=json.dumps(message),
        properties=pika.BasicProperties(
            delivery_mode=2,
            content_type="application/json",
        ),
    )
    connection.close()
