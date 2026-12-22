# Phase 9 — Ordonnancement (purge)

**Objectif** : Automatiser des tâches récurrentes — ici, purger les commandes anciennes et nettoyer les données obsolètes via un ordonnanceur (scheduler).

**Pourquoi maintenant** : En production, les données s'accumulent — commandes terminées depuis des mois, logs périmés, index désynchronisés. Sans nettoyage automatique, la base grossit, les requêtes ralentissent, le stockage coûte. Un ordonnanceur exécute ces tâches à intervalles réguliers, sans intervention humaine.

**Analogie intégration** : c'est un **batch planifié** — l'équivalent d'un job cron en intégration, ou d'un ETL qui tourne la nuit. La différence avec le worker RabbitMQ/Kafka : le worker réagit à un événement (réactif), l'ordonnanceur se déclenche dans le temps (proactif).

---

## Concepts clés

### Scheduler — Ordonnanceur

Un ordonnanceur exécute des tâches à des moments définis (toutes les heures, tous les jours à 3h, etc.). En Python, `APScheduler` est la bibliothèque de référence.

### Cron expression — Planification

La syntaxe cron définit quand une tâche s'exécute : `minute heure jour mois jour_semaine`. Exemples :
- `0 3 * * *` → tous les jours à 3h00
- `*/15 * * * *` → toutes les 15 minutes
- `0 0 * * 0` → tous les dimanches à minuit

### Purge — Nettoyage des données

Supprimer ou archiver les données qui ne sont plus nécessaires. Règles importantes :
- Ne jamais supprimer sans critère clair (âge, statut)
- Logger ce qui est supprimé (traçabilité)
- Idempotent : relancer la purge ne doit pas causer de problème

---

## Étapes

### 9.1 — Installer APScheduler

**Problème résolu** : On a besoin d'un ordonnanceur pour exécuter des tâches récurrentes.

**Ce qui a été fait** :

1. `uv add apscheduler` — bibliothèque d'ordonnancement Python

**APScheduler vs Airflow** :
- APScheduler = réveil simple (lance une fonction à intervalle). Suffisant pour des jobs de purge/synchro.
- Airflow = orchestrateur de pipelines complexes (DAG, dépendances, retries). Pour les équipes data/analytics.

**Statut** : ✅ Fait

---

### 9.2 — Créer le scheduler avec un job de purge

**Problème résolu** : Les commandes terminées s'accumulent dans la base. Il faut les purger automatiquement.

**Ce qui a été fait** :

1. Création de `scheduler.py` — processus séparé (comme le worker) :
   - `BlockingScheduler` → bloque et attend les horaires d'exécution
   - `purge_old_orders()` → supprime les commandes `delivered` de plus de 30 jours (bulk delete SQL)
   - Job cron : `hour=3, minute=0` → tous les jours à 3h00
   - Job intervalle : `hours=6` → réindexation OpenSearch toutes les 6h (réutilise `reindex_all`)
2. Test manuel : `purge_old_orders()` → « aucune commande à supprimer » (idempotent)

**Concepts clés** :
- `BlockingScheduler` → processus dédié, comme `start_consuming()` de RabbitMQ
- `"cron", hour=3` → syntaxe cron (équivalent `0 3 * * *`)
- `"interval", hours=6` → intervalle régulier (plus simple que cron)
- `delete().where()` → suppression SQL en masse (efficace)
- Idempotent : relancer la purge ne supprime rien de plus

**Lancement** :

```bash
cd backend && uv run python -m resto_api.scheduler
# → [scheduler] Démarré — purge_orders + reindex_opensearch
```

**Statut** : ✅ Fait

---

### 9.3 — Ajouter un job de réindexation OpenSearch

**Problème résolu** : Si l'index OpenSearch se désynchronise (crash, bug), il faut un filet de sécurité.

**Ce qui a été fait** :

1. Réutilisation de `reindex_all()` de la Phase 8 dans le scheduler
2. Planifié toutes les 6 heures (`"interval", hours=6`)
3. Complémentaire à l'indexation à l'écriture (étape 8.3) — ceinture et bretelles

**Concepts clés** :
- Indexation à l'écriture = temps réel mais peut rater un document
- Réindexation périodique = filet de sécurité, corrige les écarts
- En intégration : c'est le pattern « delta sync + full sync périodique »

**Statut** : ✅ Fait

---

### 9.4 — Tests de l'ordonnanceur

**Problème résolu** : Vérifier que la purge supprime les bonnes commandes et garde les récentes.

**Ce qui a été fait** :

1. Création de `tests/test_scheduler.py` — 2 tests :
   - `test_purge_deletes_old_delivered_orders` : crée une commande, la marque `delivered` + 31 jours → purge → 0 commandes
   - `test_purge_keeps_recent_orders` : crée une commande récente → purge → 1 commande (pas supprimée)
2. `patch("resto_api.scheduler.SessionLocal", SessionTest)` → redirige la purge vers la base de test

**Concepts clés** :
- Tester les deux cas : suppression ET conservation (un contrôle ne vaut que s'il a été vu échouer)
- `SessionLocal` vs `SessionTest` : le scheduler utilise la session principale, les tests doivent patcher pour utiliser la base de test
- Simuler le temps (`created_at = utcnow() - timedelta(days=31)`) plutôt qu'attendre 30 jours

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 32 passed (30 existants + 2 scheduler)
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/scheduler.py` | Ordonnanceur APScheduler — purge quotidienne + réindexation toutes les 6h |
| `backend/src/resto_api/reindex.py` | Réutilisé par le scheduler (créé en Phase 8) |
| `backend/tests/test_scheduler.py` | 2 tests : purge supprime les anciennes + garde les récentes |

## Concepts clés à apprendre

- [x] APScheduler (ordonnanceur Python)
- [x] Cron expression (syntaxe de planification)
- [x] Purge de données (critères, traçabilité, idempotence)
- [x] Batch planifié vs réactif (scheduler vs worker)
- [x] Réindexation périodique (synchro source de vérité → index)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
