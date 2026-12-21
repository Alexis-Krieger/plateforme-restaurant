import json
import smtplib
from email.message import EmailMessage

from confluent_kafka import Consumer

from resto_api.config import settings


def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = "notifications@plateforme.local"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.send_message(msg)


def main():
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
        consumer.close()


if __name__ == "__main__":
    main()
