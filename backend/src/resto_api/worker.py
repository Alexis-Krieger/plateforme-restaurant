"""Worker RabbitMQ — traite les commandes en arrière-plan (Phase 9).

Ce processus tourne séparément de l'API (un autre conteneur ou terminal).
Il écoute la queue "order_created" et envoie un email de confirmation pour chaque commande.

Patron work queue : l'API publie un message (fire-and-forget), le worker le traite à son rythme.
En intégration, c'est le découplage producteur/consommateur — l'API reste rapide car elle ne fait
pas le travail lourd (envoi d'email) elle-même.

basic_ack = accusé de réception. Sans ça, RabbitMQ renverrait le message à un autre worker.
prefetch_count=1 = un seul message à la fois (évite de surcharger le worker).
"""

import json
import smtplib
from email.message import EmailMessage

import pika

from resto_api.config import settings


def send_email(to: str, subject: str, body: str) -> None:
    """Envoie un email via le serveur SMTP (MailHog en dev)."""
    msg = EmailMessage()
    msg["From"] = "resto@plateforme.local"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.send_message(msg)


def callback(ch, method, properties, body):
    """Traite un message de la queue order_created.

    ch = channel AMQP, method = métadonnées de livraison, body = contenu JSON.
    basic_ack confirme le traitement — RabbitMQ supprime alors le message de la queue.
    """
    message = json.loads(body)
    print(f"[worker] Commande reçue : #{message['order_id']}")

    send_email(
        to=f"{message['customer_name']}@exemple.com",
        subject=f"Commande #{message['order_id']} confirmée",
        body=(
            f"Bonjour {message['customer_name']},\n\n"
            f"Votre commande #{message['order_id']} de {message['total']} € "
            f"a bien été reçue.\n\n"
            f"Merci pour votre confiance !"
        ),
    )
    print(f"[worker] Email envoyé à {message['customer_name']}@exemple.com")

    ch.basic_ack(delivery_tag=method.delivery_tag)
    print(f"[worker] Commande #{message['order_id']} traitée ✓")


def main():
    """Démarre le worker — boucle infinie d'écoute sur la queue."""
    params = pika.URLParameters(settings.rabbitmq_url)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()

    channel.queue_declare(queue="order_created", durable=True)
    # Un seul message à la fois — le worker doit finir avant d'en recevoir un autre
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue="order_created", on_message_callback=callback)

    print("[worker] En attente de commandes... (Ctrl+C pour quitter)")
    channel.start_consuming()


if __name__ == "__main__":
    main()