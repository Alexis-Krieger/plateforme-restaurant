# Phase 4 — Cache et performances (Redis)

**Objectif** : Accélérer les lectures fréquentes (liste restaurants, menus) en les mettant en cache Redis, sans sacrifier la fraîcheur des données.

**Pourquoi maintenant** : L'API fonctionne, elle est sécurisée, mais chaque requête GET fait un aller-retour en base. Redis stocke les réponses en mémoire — les lectures répétées sont servies en ~1ms au lieu de ~10-50ms.

**Analogie intégration** : cache de référentiel — on ne rappelle pas le partenaire à chaque message, on garde une copie locale avec une durée de validité (TTL).

---

## Concepts clés

### Redis — Base de données en mémoire

Redis stocke des paires clé/valeur **en RAM** (pas sur disque). C'est ce qui le rend rapide : lire en mémoire ~1ms vs lire sur disque via SQL ~10-50ms.

Cas d'usage : cache, sessions, files d'attente, compteurs temps réel.

### TTL (Time To Live) — Durée de validité du cache

Chaque entrée cache a une durée de vie. Passé le TTL, Redis supprime l'entrée automatiquement → la prochaine requête ira en base et re-remplira le cache.

TTL court (30s) = données fraîches, peu de gain.
TTL long (5min) = gros gain de perf, risque de données périmées.

### Cache-aside pattern — La stratégie de cache

1. L'API cherche d'abord dans Redis (cache hit → retour immédiat)
2. Si absent (cache miss) → requête PostgreSQL → stocke le résultat dans Redis
3. Quand les données changent (POST, PATCH, DELETE) → on invalide le cache

C'est le pattern le plus courant et le plus simple à comprendre.

---

## Étapes

### 4.1 — Installer et démarrer Redis

**Problème résolu** : On a besoin d'un serveur de cache en mémoire.

**Ce qui a été fait** :

1. Lancement de Redis 7.4 en conteneur Docker :
   ```bash
   docker run -d --name redis -p 6379:6379 redis:7.4
   ```
2. Port standard 6379 redirigé vers la machine hôte

**Vérification** :

```bash
docker exec redis redis-cli ping
# → PONG
```

**Statut** : ✅ Fait

---

### 4.2 — Connecter l'API à Redis

**Problème résolu** : L'API doit pouvoir lire et écrire dans Redis.

**Ce qui a été fait** :

1. `uv add redis` — client Redis officiel pour Python
2. Ajout de `redis_url` dans `config.py` (`redis://localhost:6379/0`)
3. Création de `cache.py` — module de cache avec 3 fonctions :
   - `cache_get(key)` : lecture du cache (retourne None si miss)
   - `cache_set(key, value, ttl)` : écriture avec durée de vie (5 min par défaut)
   - `cache_delete(pattern)` : invalidation par pattern (ex: `restaurants:*`)

**Concepts clés** :
- Redis stocke des chaînes → sérialisation JSON (`json.dumps` / `json.loads`)
- TTL = durée de vie du cache (300s = 5 minutes par défaut)
- Un seul client Redis partagé (pool de connexions géré par la librairie)

**Statut** : ✅ Fait

---

### 4.3 — Mettre en cache les lectures (GET)

**Problème résolu** : Les requêtes de consultation répétées surchargent la base inutilement.

**Ce qui a été fait** :

Modification de 3 endpoints dans `main.py` avec le pattern cache-aside :
1. `list_restaurants` → clé `restaurants:all`
2. `get_restaurant` → clé `restaurants:{id}`
3. `list_menu_items` → clé `menu:{restaurant_id}`
4. Conversion SQLAlchemy → dict via `model_validate().model_dump()` pour la sérialisation JSON

**Pattern cache-aside** :
```
1. cache_get(clé)       → chercher dans Redis
2. Si miss → SQL        → aller en base
3. cache_set(clé, data) → stocker pour la prochaine fois
```

**Convention des clés Redis** :

| Clé | Contenu |
|-----|---------|
| `restaurants:all` | Liste de tous les restaurants |
| `restaurants:{id}` | Détail d'un restaurant |
| `menu:{id}` | Menu d'un restaurant |

**Statut** : ✅ Fait

---

### 4.4 — Invalider le cache à l'écriture

**Problème résolu** : Quand les données changent, le cache doit être vidé pour éviter de servir des données périmées.

**Ce qui a été fait** :

1. `create_restaurant` → `cache_delete("restaurants:*")` (invalide liste + détails)
2. `create_menu_item` → `cache_delete(f"menu:{restaurant_id}")` (invalide le menu du restaurant)
3. Création d'un utilisateur `testrestaurateur` dans Keycloak (rôle restaurateur)

**Vérification** :

```bash
# GET /restaurants → cache rempli (KEYS montre "restaurants:all")
# POST /restaurants → cache invalidé (KEYS retourne vide)
# GET /restaurants → cache miss → retour en base → nouveau restaurant inclus
```

**Concepts clés** :
- `cache_delete("restaurants:*")` = invalidation par pattern (wildcard)
- L'invalidation doit couvrir toutes les clés impactées (liste ET détails)
- Pas d'invalidation sur les commandes (pas cachées — données trop dynamiques)

**Statut** : ✅ Fait

---

### 4.5 — Tests du cache (hit, miss, invalidation)

**Problème résolu** : Vérifier que le cache fonctionne et que l'invalidation est correcte.

**Ce qui a été fait** :

1. Mise à jour de `conftest.py` — `redis_client.flushdb()` avant et après chaque test (isolation cache)
2. Création de `tests/test_cache.py` — 4 tests spécifiques :
   - `test_cache_hit` : 2e appel servi depuis Redis (clé présente, même résultat)
   - `test_cache_invalidation_on_create` : POST vide le cache, GET suivant contient les nouvelles données
   - `test_cache_menu_invalidation` : POST menu-item vide seulement le cache du menu concerné
   - `test_cache_ttl` : les clés ont bien une durée de vie (TTL > 0)

**Concepts clés** :
- `redis_client.flushdb()` = purge complète de la base Redis (isolation entre tests)
- Tester le cache c'est vérifier 3 choses : le hit, le miss, et l'invalidation
- Sans flush entre tests, le cache peut provoquer des faux positifs (données périmées d'un test précédent)

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 19 passed (15 existants + 4 cache)
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/cache.py` | Module cache Redis — `cache_get`, `cache_set`, `cache_delete` (cache-aside) |
| `backend/src/resto_api/config.py` | Ajout de `redis_url` |
| `backend/src/resto_api/main.py` | Cache-aside sur les GET + invalidation sur les POST |
| `backend/tests/test_cache.py` | 4 tests : cache hit, invalidation create, invalidation menu, TTL |

## Concepts clés à apprendre

- [x] Redis (clé/valeur en mémoire, TTL)
- [x] Cache-aside pattern (hit, miss, invalidation)
- [x] Sérialisation JSON (stocker des objets en cache)
- [x] TTL (compromis fraîcheur vs performance)
- [x] Invalidation de cache (par pattern wildcard)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
