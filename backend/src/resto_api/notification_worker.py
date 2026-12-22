"""Worker de notification Kafka — envoie des emails sur événements (Phase 10).

Contrairement au worker RabbitMQ (worker.py) qui consomme des messages point-à-point,
ce worker est un consumer Kafka : il lit un flux d'événements partagé.

group.id = "notification-service" : Kafka sait où ce consumer en est dans le flux (offset).
Si le worker redémarre, il reprend là où il s'est arrêté.
auto.offset.reset = "earliest" : au premier démarrage, lire depuis le début du topic.

poll(timeout=1.0) : attend 1s max un message, puis reboucle. Ça permet au KeyboardInterrupt
de couper proprement (sinon la boucle ne rend jamais la main).
"""

import json
import smtplib
from email.message import EmailMessage

from confluent_kafka import Consumer

from resto_api.config import settings


def send_email(to: str, subject: str, body: str) -> None:
    """Envoie un email via SMTP (MailHog en dev)."""
    msg = EmailMessage()
    msg["From"] = "notifications@plateforme.local"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.send_message(msg)


def main():
    """Boucle de consommation Kafka — filtre les événements order_created."""
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap_servers,
        "group.id": "notification-service",
        "auto.offset.reset": "earliest",
    })

    consumer.subscribe(["order-events"])
    print("[notif] En attente d'événements... (Ctrl+C pour quitter)")

    try:
        while True:
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue
            if msg.error():
                print(f"[notif] Erreur : {msg.error()}")
                continue

            event = json.loads(msg.value())
            if event.get("type") == "order_created":
                print(f"[notif] Événement reçu : commande #{event['order_id']}")
                send_email(
                    to=f"{event['customer_name']}@exemple.com",
                    subject=f"Commande #{event['order_id']} confirmée",
                    body=(
                        f"Bonjour {event['customer_name']},\n\n"
                        f"Votre commande #{event['order_id']} de {event['total']} € "
                        f"a bien été reçue.\n\n"
                        f"Merci pour votre confiance !"
                    ),
                )
                print(f"[notif] Email envoyé à {event['customer_name']}@exemple.com")
    except KeyboardInterrupt:
        pass
    finally:
        # Ferme proprement le consumer — commit l'offset pour ne pas relire les mêmes messages
        consumer.close()


if __name__ == "__main__":
    main()
