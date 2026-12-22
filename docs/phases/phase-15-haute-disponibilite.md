# Phase 15 — Haute disponibilité et résilience

## Pourquoi cette phase ?

Jusqu'ici, si une dépendance tombe (Redis, PostgreSQL…), l'API échoue immédiatement. En production, un service doit **survivre aux pannes** : réessayer, se protéger, et continuer à servir même en mode dégradé.

### Analogie intégration

C'est comme un flux avec retry, dead letter et connecteur de secours : on ne rejette pas un message au premier timeout, on réessaie, et si le système cible est durablement down, on bascule sur un repli.

## Étapes

### 15.1 — Concepts de résilience

**Objectif** : Comprendre les 4 patterns fondamentaux.

**Statut** : ✅ Fait

| Pattern | Principe | Analogie |
|---|---|---|
| **Retry** | Réessayer avec délai croissant | Retry d'un connecteur de flux |
| **Circuit breaker** | Couper les appels après N échecs | Désactiver un flux en erreur |
| **Timeout** | Ne jamais attendre indéfiniment | Timeout HTTP sur un appel sortant |
| **Fallback** | Chemin de secours si le principal échoue | File de repli, lecture en base si cache down |

---

### 15.2 — Retry avec backoff exponentiel

**Objectif** : Réessayer les appels Redis échoués avec délai croissant.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- Librairie `tenacity` ajoutée au backend
- Décorateur `@retry` sur les fonctions de cache (`_cache_get`, `_cache_set`, `_cache_delete`)
- Configuration : `retry_if_exception_type((ConnectionError, TimeoutError))`, 2 tentatives, backoff exponentiel (0.5s, 1s)
- Testé : arrêt de Redis pendant une requête → retry réussi au retour de Redis (4.5s au lieu d'un échec immédiat)

**Commande de vérification** :
```bash
docker compose stop redis && sleep 2 && docker compose start redis &
curl -sk https://resto.local/api/restaurants
# → status 200, duration ~4-5s (retry en cours)
```

---

### 15.3 — Circuit breaker

**Objectif** : Arrêter d'appeler un service en panne pour le laisser récupérer.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- Librairie `pybreaker` ajoutée au backend
- `redis_breaker = CircuitBreaker(fail_max=2, reset_timeout=30)` dans cache.py
- Décorateur `@redis_breaker` au-dessus de `@retry` (le circuit breaker enveloppe le retry)
- 3 états : FERMÉ (normal) → OUVERT (après 2 échecs, bloque tout 30s) → SEMI-OUVERT (teste un appel)

**Commande de vérification** :
```bash
docker compose stop redis
for i in $(seq 1 5); do curl -sk -o /dev/null -w "%{http_code} %{time_total}s\n" https://resto.local/api/restaurants; done
# → 1ère requête ~17s (retry), suivantes ~0.02s (circuit ouvert), toutes en 200
docker compose start redis
```

---

### 15.4 — Timeouts

**Objectif** : Ne jamais attendre indéfiniment une réponse.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- `socket_timeout=2` et `socket_connect_timeout=2` sur le client Redis
- Limite chaque opération Redis à 2 secondes maximum
- Note : en environnement Docker, le timeout OS TCP (~13s) intervient avant le socket_timeout quand un conteneur est arrêté (les paquets sont perdus au lieu d'être refusés). En production réelle, le timeout de 2s fonctionne car le refus de connexion est immédiat.

---

### 15.5 — Graceful degradation (dégradation gracieuse)

**Objectif** : Continuer à servir même si une dépendance est down.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- Fonctions publiques `cache_get/set/delete` enveloppent les fonctions internes `_cache_get/set/delete`
- Attrapent `ConnectionError`, `TimeoutError` et `CircuitBreakerError`
- Si Redis down → log warning + retour None → l'API lit directement en base de données
- L'utilisateur ne voit **aucune erreur** : toutes les requêtes retournent 200

---

### 15.6 — Réplication et failover (concepts)

**Objectif** : Comprendre les patterns d'infra pour la haute disponibilité.

**Statut** : ✅ Fait (concepts)

| Service | Réplication | Failover |
|---|---|---|
| PostgreSQL | 1 primaire + réplicas en lecture | Promotion automatique du réplica |
| Redis | Redis Sentinel ou Cluster | Bascule automatique sur un autre nœud |
| API | Scaling horizontal (N instances) | Load balancer redirige vers les saines |

Non implémenté (nécessite plusieurs nœuds) — le concept est couvert.

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/cache.py` | Ajout retry (tenacity), circuit breaker (pybreaker), timeouts, fallback graceful degradation |

Le code de résilience est concentré dans `cache.py` — les fonctions publiques (`cache_get/set/delete`) enveloppent les fonctions internes (`_cache_get/set/delete`) avec retry + circuit breaker + fallback.

## Erreurs rencontrées

| Problème | Cause | Solution |
|---|---|---|
| Gauge Prometheus `DuplicateTimeseries` | Uvicorn reload réimporte le module | `try/except ValueError` pour réutiliser le Gauge existant |
| Première requête à 31s avec Redis down | Pas de timeout explicite sur le client Redis | `socket_timeout=2, socket_connect_timeout=2` |
| Timeout de 2s non respecté dans Docker | TCP SYN perdu (conteneur arrêté, IP encore routable) → timeout OS ~13s | Réduit `fail_max=2` et `stop_after_attempt(2)` pour ouvrir le circuit plus vite |

## Ce que j'ai appris

- Les 4 patterns de résilience : retry, circuit breaker, timeout, fallback
- `tenacity` : décorateur `@retry` avec backoff exponentiel, filtrage par type d'exception
- `pybreaker` : circuit breaker 3 états (fermé → ouvert → semi-ouvert)
- L'ordre des décorateurs compte : `@circuit_breaker` au-dessus de `@retry`
- Le pattern wrapper (fonction publique + fonction interne `_`) pour séparer résilience et fallback
- En Docker, l'arrêt d'un conteneur ne refuse pas la connexion immédiatement (paquets perdus → timeout OS)
- La résilience code (retry/circuit breaker) complète la résilience infra (réplication/failover)
