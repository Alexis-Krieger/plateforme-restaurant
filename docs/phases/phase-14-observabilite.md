# Phase 14 — Observabilité (Logs, Métriques, Traces)

## Pourquoi cette phase ?

Ton application tourne, les services communiquent, les secrets sont protégés. Mais **comment tu sais que tout va bien ?**

Aujourd'hui, pour savoir si l'API a un problème, tu fais `docker compose logs api` et tu lis du texte brut. En production avec 10 services et 1000 requêtes par seconde, c'est impossible.

L'observabilité répond à 3 questions :

| Pilier | Question | Outil |
|---|---|---|
| **Logs** | Que s'est-il passé ? | Logs structurés (JSON) |
| **Métriques** | Comment ça performe ? | Prometheus + Grafana |
| **Traces** | Où est passée la requête ? | (concepts, pas implémenté) |

### Analogie intégration

En intégration, tu as sûrement un outil de supervision des flux (un dashboard qui montre les flux en erreur, le nombre de messages traités, les temps de réponse). C'est exactement la même chose, mais pour des microservices.

## Étapes

### 14.1 — Les 3 piliers de l'observabilité

**Objectif** : Comprendre la différence entre logs, métriques et traces.

**Statut** : ✅ Fait (concepts expliqués : logs = détail, métriques = tendance, traces = diagnostic)

---

### 14.2 — Logs structurés (JSON)

**Objectif** : Remplacer les logs texte par des logs JSON exploitables.

**Statut** : ✅ Fait

**Pourquoi** : Un log texte `INFO: 172.18.0.16 - "GET /restaurants" 200 OK` est lisible par un humain mais pas par une machine. Un log JSON `{"method": "GET", "path": "/restaurants", "status": 200, "duration_ms": 12}` peut être filtré, agrégé, alerté automatiquement.

---

### 14.3 — Métriques avec Prometheus

**Objectif** : Exposer des métriques sur l'API et les collecter avec Prometheus.

**Statut** : ✅ Fait

**Pourquoi** : Les métriques sont des chiffres dans le temps (nombre de requêtes, temps de réponse, taux d'erreurs). Prometheus les collecte en "tirant" (pull) les données depuis un endpoint `/metrics` de l'application.

**Ce qui a été fait** :
- `prometheus-fastapi-instrumentator` ajouté au backend
- `Instrumentator().instrument(app).expose(app)` dans main.py → endpoint `/metrics` automatique
- Service Prometheus dans compose.yaml (port 9091, scrape toutes les 15s)
- Fichier `prometheus/prometheus.yml` : job `resto-api` pointant sur `api:8000`

**Commandes de vérification** :
```bash
curl -sk https://resto.local/api/metrics    # Métriques brutes
# Prometheus UI : http://localhost:9091 → Status → Targets → resto-api UP
```

---

### 14.4 — Dashboard Grafana

**Objectif** : Visualiser les métriques dans un dashboard Grafana.

**Statut** : ✅ Fait

**Pourquoi** : Prometheus stocke les données, Grafana les affiche. Un dashboard montre en un coup d'œil si le système est sain ou non.

**Ce qui a été fait** :
- Service Grafana dans compose.yaml (port 3000, volume `grafana_data`)
- Data source Prometheus connectée (`http://prometheus:9090`)
- Dashboard "Resto API" avec 5 panneaux (les 4 signaux dorés + tableau OK/KO) :
  - Requêtes par seconde : `rate(http_requests_total[1m])`
  - Latence moyenne : `rate(http_request_duration_seconds_sum[1m]) / rate(http_request_duration_seconds_count[1m])`
  - Taux d'erreurs : `rate(http_requests_total{status=~"4xx|5xx"}[1m]) / rate(http_requests_total[1m])`
  - Requêtes en cours : `http_requests_in_progress`
  - OK/KO par endpoint : `round(sum by (handler, status) (increase(http_requests_total[5m])))`
  - État des dépendances : `app_dependency_up` (Stat, 1=OK, 0=KO)

**Accès** : http://localhost:3000 (admin/admin)

---

### 14.5 — Health checks approfondis

**Objectif** : Créer un endpoint `/health` qui vérifie toutes les dépendances.

**Statut** : ✅ Fait

**Pourquoi** : Un health check basique dit "l'API répond". Un health check approfondi dit "l'API répond ET PostgreSQL est joignable ET Redis est joignable". C'est ce que Docker et Kubernetes utilisent pour savoir si un service est vraiment opérationnel.

**Ce qui a été fait** :
- `/health` vérifie PostgreSQL (`SELECT 1`) et Redis (`ping()`)
- Retourne 200 `{"status": "ok"}` si tout va bien, 503 `{"status": "degraded"}` sinon
- Healthcheck Docker ajouté dans compose.yaml (Python urllib, interval 30s, 3 retries)
- Testé : arrêt de Redis → `unhealthy` → relance → `healthy`
- Métrique custom `app_dependency_up` (Gauge Prometheus) : 1=ok, 0=ko par dépendance

**Commandes de vérification** :
```bash
curl -sk https://resto.local/api/health                  # Doit retourner ok
docker compose stop redis && sleep 100 && docker compose ps api  # → unhealthy
docker compose start redis && sleep 35 && docker compose ps api  # → healthy
```

---

### 14.6 — Alerting (concepts)

**Objectif** : Comprendre comment configurer des alertes sur les métriques.

**Statut** : ✅ Fait (concepts)

**Ce qui a été couvert** :
- Prometheus AlertManager : règles sur métriques (taux d'erreur > 5%, latence > 2s, health check KO)
- Grafana : alertes visuelles sur panneaux + notifications (email, Slack, Teams, PagerDuty)
- 3 règles d'alerting : actionnable, pas trop fréquente, proportionnée à la gravité
- Non implémenté (concept uniquement) — l'infrastructure est en place pour l'ajouter

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/logging_config.py` | Logs structurés JSON — `setup_logging()` avec pythonjsonlogger |
| `backend/src/resto_api/main.py` | Middleware de log (durée, statut, IP) + health check approfondi + métriques Prometheus |
| `prometheus/prometheus.yml` | Config Prometheus — scrape l'API toutes les 15s |
| `compose.yaml` | Services Prometheus (9091) + Grafana (3000) + healthcheck Docker sur l'API |

## Erreurs rencontrées

| Problème | Cause | Solution |
|---|---|---|
| Logs de démarrage Uvicorn en texte brut | Uvicorn écrase la config logging | `log_config=None` dans `uvicorn.run()` |
| Docker utilisait l'ancien CMD | Dockerfile appelait uvicorn directement | CMD changé vers `uv run resto-api`, host via env var |
| Swagger "Unable to render" via reverse proxy | FastAPI ne connaissait pas son préfixe `/api` | `root_path=os.getenv("ROOT_PATH", "")` |
| Health check Docker "starting" indéfiniment | `curl` absent de python:3.11-slim | Remplacé par `python -c "urllib.request.urlopen(...)"` |
| Port 9090 en conflit (Prometheus vs S3Mock) | S3Mock occupait déjà le port | Prometheus mappé sur 9091 externe |

## Ce que j'ai appris

- Les 3 piliers de l'observabilité : logs (détail), métriques (tendance), traces (parcours)
- Logs structurés JSON vs texte brut : exploitables par machine, filtrables, agrégables
- Prometheus fonctionne en pull (il interroge l'API), pas en push
- Les 4 signaux dorés (Google SRE) : trafic, latence, erreurs, saturation
- PromQL : `rate()` pour le débit/s, `increase()` pour le total, `sum by()` pour grouper
- Grafana : connecter une data source, créer des panneaux, choisir la visualisation
- Health check readiness : vérifier les dépendances, pas juste le processus
- Docker healthcheck : unhealthy après N échecs consécutifs → orchestrateur peut réagir
- Stack PLG (Prometheus + Loki + Grafana) : standard en entreprise pour l'observabilité
