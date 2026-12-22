"""Publication de messages dans RabbitMQ (Phase 9).

RabbitMQ = broker de messages point-à-point. Chaque message est consommé par UN seul worker
(contrairement à Kafka/events.py où plusieurs consumers lisent le même événement).
C'est le patron work queue : on distribue les tâches à traiter (envoi d'email, etc.).

Connexion éphémère : ouvrir → publier → fermer. En production, on garderait un pool de connexions.
connection_attempts=1 et socket_timeout=5 évitent un blocage infini si RabbitMQ est down.
"""

import json

import pika

from resto_api.config import settings


def get_connection():
    """Ouvre une connexion AMQP vers RabbitMQ avec timeout."""
    params = pika.URLParameters(settings.rabbitmq_url)
    # Un seul essai, 5s max — en CI ou sans RabbitMQ, on échoue vite plutôt que de bloquer
    params.connection_attempts = 1
    params.socket_timeout = 5
    return pika.BlockingConnection(params)


def publish_message(queue: str, message: dict) -> None:
    """Publie un message JSON dans une queue RabbitMQ.

    queue_declare est idempotent : crée la queue si absente, ne fait rien si elle existe déjà.
    delivery_mode=2 = message persistant (survit à un redémarrage de RabbitMQ).
    """
    connection = get_connection()
    channel = connection.channel()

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
