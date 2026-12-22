# Phase 7 — Architecture événementielle (Kafka)

**Objectif** : Ajouter un bus d'événements avec Apache Kafka pour diffuser les événements métier (commande créée, statut modifié) à plusieurs consommateurs indépendants.

**Pourquoi maintenant** : En Phase 6, RabbitMQ fait du point-à-point — un message, un consommateur. Si on veut que plusieurs services réagissent au même événement (notification, analytics, tableau de bord), il faut un modèle publish/subscribe avec historique. Kafka résout ça.

**Analogie intégration** : RabbitMQ = boîte aux lettres (un message est retiré quand lu). Kafka = journal de bord (les événements restent, chaque lecteur avance à son rythme). En intégration, c'est la différence entre un flux point-à-point et un bus d'événements (ESB event-driven).

---

## Concepts clés

### Kafka vs RabbitMQ — Deux modèles complémentaires

| | RabbitMQ (Phase 6) | Kafka (Phase 7) |
|---|---|---|
| **Modèle** | Queue (point-à-point) | Log (publish/subscribe) |
| **Message consommé** | Retiré de la queue | Reste dans le topic (rétention) |
| **Consommateurs** | Un seul par message | Plusieurs groupes indépendants |
| **Cas d'usage** | Tâches async (traitement commande) | Événements métier (notification, analytics) |
| **Analogie** | Email (lu = supprimé) | Journal (chacun lit à son rythme) |

### Topic — Le canal d'événements

Un **topic** est un flux d'événements nommé (ex : `order-events`). Les producteurs y publient, les consommateurs s'y abonnent. Contrairement à une queue RabbitMQ, les messages restent dans le topic pendant la durée de rétention.

### Consumer Group — Lecture indépendante

Chaque **consumer group** maintient sa propre position (offset) dans le topic. Plusieurs groupes peuvent lire les mêmes événements indépendamment, sans se gêner.

### Partition — Parallélisme

Un topic est découpé en **partitions** pour le parallélisme. Chaque partition est un log ordonné. Les messages avec la même clé vont toujours dans la même partition (ordre garanti par clé).

---

## Étapes

### 7.1 — Installer et démarrer Kafka

**Problème résolu** : On a besoin d'un bus d'événements en local.

**Ce qui a été fait** :

1. Lancement d'Apache Kafka 4.0 en mode KRaft (sans ZooKeeper) :
   ```bash
   docker run -d --name kafka -p 9092:9092 apache/kafka:4.0.0
   ```
2. Port 9092 = protocole Kafka (producteurs, consommateurs, admin)
3. Pas d'IHM intégrée (contrairement à RabbitMQ) — tout se fait en CLI
4. Vérification avec création/listing d'un topic de test

**Piège Git Bash** : les chemins `/opt/...` sont convertis en chemins Windows. Solution : préfixer avec `MSYS_NO_PATHCONV=1`.

**Commandes utiles** :

```bash
# Créer un topic
MSYS_NO_PATHCONV=1 docker exec kafka /opt/kafka/bin/kafka-topics.sh --create --topic nom-topic --bootstrap-server localhost:9092

# Lister les topics
MSYS_NO_PATHCONV=1 docker exec kafka /opt/kafka/bin/kafka-topics.sh --list --bootstrap-server localhost:9092
```

**Statut** : ✅ Fait

---

### 7.2 — Connecter l'API à Kafka (producteur)

**Problème résolu** : L'API doit diffuser un événement métier à chaque commande, lisible par plusieurs consommateurs indépendants.

**Ce qui a été fait** :

1. `uv add confluent-kafka` — client Kafka officiel (Confluent)
2. Ajout de `kafka_bootstrap_servers` dans `config.py` (`localhost:9092`)
3. Création de `events.py` — module événementiel :
   - `producer` : singleton réutilisable (contrairement à RabbitMQ qui ouvre/ferme)
   - `publish_event(topic, key, event)` : publie un événement JSON dans un topic
4. Ajout de `publish_event()` dans `create_order` (après le `publish_message` RabbitMQ)
5. Clé de partition = `restaurant_id` → ordre garanti par restaurant

**Concepts clés** :
- `Producer({"bootstrap.servers": ...})` → client réutilisable (bufferise les envois)
- `flush()` → force l'envoi immédiat (le producteur bufferise par défaut)
- `key` → clé de partition, garantit l'ordre des événements par entité
- `auto.create.topics.enable` → Kafka crée le topic au premier message (désactiver en prod)
- Coexistence RabbitMQ (tâche) + Kafka (événement) = pattern courant en intégration

**Vérification** :

```bash
# Lister les topics (order-events doit apparaître)
MSYS_NO_PATHCONV=1 docker exec kafka /opt/kafka/bin/kafka-topics.sh --list --bootstrap-server localhost:9092

# Lire les événements depuis le début
MSYS_NO_PATHCONV=1 docker exec kafka /opt/kafka/bin/kafka-console-consumer.sh --topic order-events --from-beginning --bootstrap-server localhost:9092 --timeout-ms 5000
```

**Statut** : ✅ Fait

---

### 7.3 — Créer un consommateur de notifications

**Problème résolu** : Un service doit consommer les événements Kafka et envoyer des notifications par email, indépendamment du worker RabbitMQ.

**Ce qui a été fait** :

1. Création de `notification_worker.py` — consommateur Kafka :
   - `Consumer({"group.id": "notification-service", ...})` : identifie ce consumer group
   - `subscribe(["order-events"])` : s'abonne au topic
   - `poll(timeout=1.0)` : modèle pull (le consommateur demande les messages)
   - Filtre sur `event["type"] == "order_created"` pour ne traiter que les bons événements
   - Envoie un email via MailHog (même pattern que le worker RabbitMQ)
2. Expéditeur différent (`notifications@plateforme.local`) pour distinguer les deux sources

**Concepts clés** :
- Modèle **pull** (Kafka) vs **push** (RabbitMQ) : le consommateur contrôle son rythme
- `group.id` → identifie le consumer group, Kafka retient sa position (offset)
- `auto.offset.reset: earliest` → lit depuis le début du topic au premier lancement
- Coexistence démontrée : une commande → 2 emails (RabbitMQ + Kafka), deux traitements indépendants

**Lancement** :

```bash
cd backend && uv run python -m resto_api.notification_worker
# → [notif] En attente d'événements...
```

**Vérification** :

```
# Passer une commande → 2 emails dans MailHog :
# 1. resto@plateforme.local (worker RabbitMQ)
# 2. notifications@plateforme.local (notification worker Kafka)
```

**Statut** : ✅ Fait

---

### 7.4 — Plusieurs consumer groups

**Problème résolu** : Prouver que plusieurs services indépendants peuvent lire les mêmes événements sans se gêner.

**Ce qui a été fait** :

1. Création de `analytics_worker.py` — 2e consommateur Kafka :
   - `group.id: "analytics-service"` (différent de `notification-service`)
   - Affiche les détails de commande dans le terminal (simulation analytics/logs)
   - Même code de consommation, traitement différent
2. Vérification : une commande → 3 traitements parallèles :
   - Worker RabbitMQ (email via `resto@`)
   - Notification worker Kafka (email via `notifications@`)
   - Analytics worker Kafka (log dans le terminal)

**Concepts clés** :
- Deux `group.id` différents = deux positions (offsets) indépendantes dans le même topic
- Ajouter un consommateur ne modifie ni le producteur ni les autres consommateurs
- Chaque group relit l'historique complet au premier lancement (`earliest`)
- C'est la différence fondamentale avec RabbitMQ : le message n'est pas « consommé », il reste dans le log

**Lancement** :

```bash
cd backend && uv run python -m resto_api.analytics_worker
# → [analytics] En attente d'événements...
```

**Statut** : ✅ Fait

---

### 7.5 — Tests de l'architecture événementielle

**Problème résolu** : Vérifier que les événements Kafka sont publiés correctement sans dépendre d'un broker.

**Ce qui a été fait** :

1. Création de `tests/test_events.py` — 2 tests avec mock :
   - `test_order_publishes_kafka_event` : vérifie que `publish_event` est appelé à la création de commande
   - `test_kafka_event_contains_order_data` : vérifie le topic (`order-events`), le type (`order_created`) et les données
2. Même pattern que `test_messaging.py` : setup (restaurant + plat), `patch`, assertions

**Concepts clés** :
- `patch("resto_api.main.publish_event")` → intercepte l'appel sans Kafka réel
- Setup identique aux tests messaging : créer restaurant + plat avant de commander
- `call_args` → récupère les arguments passés au mock (positionnels ou nommés)

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 28 passed (26 existants + 2 events)
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/events.py` | Publication Kafka — `publish_event` (publish-subscribe) |
| `backend/src/resto_api/notification_worker.py` | Consumer Kafka (group: notification-service) — envoie des emails |
| `backend/src/resto_api/analytics_worker.py` | Consumer Kafka (group: analytics-service) — trace pour analyse |
| `backend/src/resto_api/config.py` | Ajout de `kafka_bootstrap_servers` |
| `backend/src/resto_api/main.py` | Ajout `publish_event()` dans `create_order` |
| `backend/tests/test_events.py` | 2 tests avec mock : événement Kafka publié, contenu correct |

## Concepts clés à apprendre

- [x] Kafka (broker, topic, partition, offset)
- [x] Publish/Subscribe vs Queue (point-à-point)
- [x] Consumer Group (lecture indépendante)
- [x] Rétention des événements (log immuable)
- [x] Clé de partition (ordre garanti par entité)
- [x] confluent-kafka (SDK Python officiel Confluent)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
