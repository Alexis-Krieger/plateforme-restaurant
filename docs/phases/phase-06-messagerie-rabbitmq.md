# Phase 6 — Messagerie asynchrone (RabbitMQ)

**Objectif** : Découpler le traitement des commandes en publiant des messages dans une file d'attente RabbitMQ, consommés par un worker asynchrone.

**Pourquoi maintenant** : L'API fait tout de manière synchrone — si on ajoute des traitements (email, notification, stats), la requête ralentit et devient fragile. Un message broker permet de découpler l'émission du traitement.

**Analogie intégration** : c'est un MOM (Message-Oriented Middleware). L'émetteur et le récepteur sont découplés. Si le worker tombe, les messages s'accumulent et seront traités au redémarrage (rejeu garanti).

---

## Concepts clés

### RabbitMQ — Courtier de messages

RabbitMQ reçoit, stocke et distribue des messages entre producteurs (l'API) et consommateurs (les workers). Il garantit que chaque message est traité **au moins une fois** (acknowledgment).

### AMQP — Le protocole

AMQP (Advanced Message Queuing Protocol) est le protocole standard des message brokers. Comme S3 pour le stockage, c'est un contrat d'interface.

Concepts :
- **Queue** = file d'attente de messages (FIFO)
- **Exchange** = routeur qui distribue les messages vers les bonnes queues
- **Binding** = règle qui lie un exchange à une queue
- **Producer** = celui qui envoie (l'API)
- **Consumer** = celui qui reçoit (le worker)

### Acknowledgment — Confirmation de traitement

Le consumer envoie un **ack** à RabbitMQ après avoir traité le message. Si le consumer plante avant l'ack, RabbitMQ renvoie le message à un autre consumer. C'est l'idempotence du traitement.

---

## Étapes

### 6.1 — Installer et démarrer RabbitMQ

**Problème résolu** : On a besoin d'un message broker en local.

**Ce qui a été fait** :

1. Lancement de RabbitMQ 4 avec le plugin management en conteneur Docker :
   ```bash
   docker run -d --name rabbitmq -p 5672:5672 -p 15672:15672 rabbitmq:4-management
   ```
2. Port 5672 = AMQP (connexion des producteurs/consommateurs)
3. Port 15672 = console web de management (login : guest/guest)

**Vérification** :

```bash
# Console web accessible
http://localhost:15672
# Login : guest / guest → dashboard visible
```

**Statut** : ✅ Fait

---

### 6.2 — Connecter l'API à RabbitMQ

**Problème résolu** : L'API doit pouvoir publier des messages dans une file d'attente.

**Ce qui a été fait** :

1. `uv add pika` — client AMQP officiel pour Python
2. Ajout de `rabbitmq_url` dans `config.py` (`amqp://guest:guest@localhost:5672/`)
3. Création de `messaging.py` — module de messagerie avec 2 fonctions :
   - `get_connection()` : ouvre une connexion AMQP
   - `publish_message(queue, message)` : publie un message JSON dans une queue

**Concepts clés** :
- `queue_declare(durable=True)` → la queue survit au redémarrage de RabbitMQ
- `delivery_mode=2` → message persistant (écrit sur disque)
- `exchange=""` → exchange par défaut, le message va directement dans la queue nommée

**Vérification** :

```bash
cd backend && uv run python -c "from resto_api.messaging import get_connection; conn = get_connection(); print('Connecté à RabbitMQ'); conn.close()"
```

**Statut** : ✅ Fait

---

### 6.3 — Publier un message à la création de commande

**Problème résolu** : Quand un client commande, l'API doit émettre un événement pour le traitement asynchrone.

**Ce qui a été fait** :

1. Ajout de `publish_message()` dans `create_order` (après le `db.commit()`)
2. Message JSON contenant : `order_id`, `restaurant_id`, `customer_name`, `total`
3. Conversion `Decimal → float` pour la sérialisation JSON (même problème que Redis en Phase 4)

**Concepts clés** :
- Publication **après** le commit → pas de message pour une commande qui n'existe pas
- Pattern fire-and-forget : l'API dépose et continue, sans attendre le traitement
- `json.dumps` ne gère que les types de base Python → convertir les types SQL (`Decimal`)

**Vérification** :

```
# Passer une commande → console RabbitMQ (http://localhost:15672)
# Queues → order_created → 1 message Ready
# Get Message(s) → JSON avec order_id, customer_name, total
```

**Statut** : ✅ Fait

---

### 6.4 — Créer un worker consommateur

**Problème résolu** : Un processus séparé doit consommer les messages et traiter les commandes.

**Ce qui a été fait** :

1. Création de `worker.py` — processus séparé qui écoute la queue `order_created`
2. Fonction `callback` : parse le JSON, affiche les infos, envoie l'ack
3. `basic_qos(prefetch_count=1)` : un seul message à la fois
4. `start_consuming()` : boucle infinie d'écoute

**Concepts clés** :
- `basic_ack` → confirme à RabbitMQ que le message est traité (sinon renvoyé)
- `prefetch_count=1` → pas de surcharge du worker
- Le worker est un processus séparé de l'API (2 terminaux)
- Si le worker tombe, les messages s'accumulent et seront traités au redémarrage

**Lancement** :

```bash
cd backend && uv run python -m resto_api.worker
# → [worker] En attente de commandes...
```

**Statut** : ✅ Fait

---

### 6.5 — Tests de la messagerie

**Problème résolu** : Vérifier que les messages sont publiés et consommés correctement.

**Ce qui a été fait** :

1. Création de `tests/test_messaging.py` — 2 tests avec mock :
   - `test_order_publishes_message` : vérifie que `publish_message` est appelé avec la bonne queue et les bonnes données
   - `test_order_message_contains_order_id` : vérifie que le message contient `order_id` et `restaurant_id`
2. Utilisation de `patch` (mock) — remplace `publish_message` par un bouchon pour tester sans RabbitMQ

**Concepts clés** :
- `patch("resto_api.main.publish_message")` = bouchon (stub) qui intercepte l'appel sans envoyer de vrai message
- `mock_publish.assert_called_once()` = vérifie que la fonction a été appelée exactement une fois
- `mock_publish.call_args[0][1]` = récupère le 2e argument positionnel (le message dict)
- Tester sans dépendance externe → tests rapides et fiables

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 26 passed (24 existants + 2 messaging)
```

**Statut** : ✅ Fait

---

### 6.6 — Notifications email (MailHog)

**Problème résolu** : Le worker traite les commandes mais n'envoie aucune notification. On veut envoyer un email de confirmation au client.

**Ce qui a été fait** :

1. Lancement de MailHog en conteneur Docker :
   ```bash
   docker run -d --name mailhog -p 1025:1025 -p 8025:8025 mailhog/mailhog
   ```
2. Port 1025 = SMTP (réception des emails envoyés par le worker)
3. Port 8025 = interface web (boîte de réception pour visualiser les emails)
4. Ajout de `smtp_host` et `smtp_port` dans `config.py`
5. Ajout de la fonction `send_email()` dans `worker.py` — utilise `smtplib` (bibliothèque standard Python)
6. Le callback du worker envoie un email de confirmation après chaque commande traitée

**Concepts clés** :
- `smtplib.SMTP` → client SMTP standard Python, pas de dépendance à installer
- `EmailMessage` → construit un email structuré (From, To, Subject, body)
- MailHog → serveur SMTP « bac à sable » qui capture tout sans envoyer vraiment
- Séparation dev/prod : en dev on utilise MailHog, en prod on changera juste `smtp_host`/`smtp_port`

**Vérification** :

```bash
# 1. Worker en écoute
cd backend && uv run python -m resto_api.worker

# 2. Passer une commande depuis le frontend

# 3. Ouvrir http://localhost:8025 → email de confirmation visible
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/messaging.py` | Publication RabbitMQ — `get_connection`, `publish_message` (point-à-point) |
| `backend/src/resto_api/worker.py` | Consumer RabbitMQ — écoute `order_created`, envoie un email (MailHog) |
| `backend/src/resto_api/config.py` | Ajout de `rabbitmq_url`, `smtp_host`, `smtp_port` |
| `backend/src/resto_api/main.py` | Ajout `publish_message()` dans `create_order` |
| `backend/tests/test_messaging.py` | 2 tests avec mock : publication appelée, contenu correct |

## Concepts clés à apprendre

- [x] RabbitMQ (broker, queue, exchange)
- [x] AMQP (protocole de messagerie)
- [x] Producer / Consumer (publication / consommation)
- [x] Acknowledgment (confirmation de traitement)
- [x] Découplage asynchrone (résilience, rejeu)
- [x] pika (SDK Python pour RabbitMQ)
- [x] smtplib (envoi d'emails, bibliothèque standard)
- [x] MailHog (serveur SMTP de dev, capture sans envoyer)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
