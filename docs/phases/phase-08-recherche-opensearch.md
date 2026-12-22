# Phase 8 — Recherche (OpenSearch)

**Objectif** : Ajouter une recherche textuelle performante sur les restaurants et les plats, en utilisant OpenSearch comme moteur de recherche.

**Pourquoi maintenant** : Avec PostgreSQL, chercher "pizza" dans les noms et descriptions nécessite des `LIKE '%pizza%'` — c'est lent, ne gère pas les fautes de frappe, et ne classe pas par pertinence. Un moteur de recherche dédié résout tout ça.

**Analogie intégration** : OpenSearch est un **index secondaire**. La base PostgreSQL reste la source de vérité (écriture), OpenSearch est un réplica optimisé pour la lecture/recherche. C'est le même pattern que les vues matérialisées ou les caches, mais spécialisé pour le texte.

---

## Concepts clés

### OpenSearch — Moteur de recherche

OpenSearch est un fork open source d'Elasticsearch. Il stocke des **documents JSON** dans des **index** et les rend cherchables en texte intégral (full-text search) en quasi temps réel.

### Index — L'équivalent d'une table

Un **index** OpenSearch est comme une table PostgreSQL, mais optimisée pour la recherche. Chaque document est un objet JSON avec des champs analysés (découpés en tokens, normalisés, etc.).

### Analyse de texte — Pourquoi c'est mieux que LIKE

Quand on indexe "Spaghetti alla carbonara", OpenSearch :
1. **Tokenise** → ["spaghetti", "alla", "carbonara"]
2. **Normalise** → minuscules, supprime les accents
3. **Stocke dans un index inversé** → "spaghetti" → [doc1, doc5, doc12]

Résultat : chercher "Carbonara" ou "carbonara" trouve le plat, avec un score de pertinence.

### Synchronisation — Garder l'index à jour

Le défi : quand on ajoute un restaurant ou un plat dans PostgreSQL, il faut aussi l'indexer dans OpenSearch. Deux stratégies :
- **Synchrone** : indexer au moment de l'écriture (simple, couplage fort)
- **Via événements** : un consommateur Kafka indexe automatiquement (découplé, plus résilient)

On commencera par la stratégie synchrone (plus simple), puis on pourra évoluer.

---

## Étapes

### 8.1 — Installer et démarrer OpenSearch

**Problème résolu** : On a besoin d'un moteur de recherche textuelle en local.

**Ce qui a été fait** :

1. Lancement d'OpenSearch 2.19 en conteneur Docker :
   ```bash
   docker run -d --name opensearch -p 9200:9200 -e "discovery.type=single-node" -e "DISABLE_SECURITY_PLUGIN=true" opensearchproject/opensearch:2.19.1
   ```
2. Port 9200 = API REST OpenSearch (standard Elasticsearch)
3. `single-node` = pas de cluster en dev
4. `DISABLE_SECURITY_PLUGIN=true` = pas de TLS/auth en local

**Pourquoi OpenSearch plutôt qu'Elasticsearch** : licence Apache 2.0 (libre) vs SSPL (restrictive). API identique, concepts identiques, SDK interchangeables.

**Vérification** :

```bash
curl -s http://localhost:9200 | python -m json.tool
# → JSON avec cluster_name, version, etc.
```

**Statut** : ✅ Fait

---

### 8.2 — Connecter l'API à OpenSearch

**Problème résolu** : L'API doit pouvoir indexer et chercher des restaurants dans OpenSearch.

**Ce qui a été fait** :

1. `uv add opensearch-py` — client Python officiel
2. Ajout de `opensearch_url` dans `config.py` (`http://localhost:9200`)
3. Création de `search.py` — module de recherche avec 3 fonctions :
   - `ensure_index()` : crée l'index `restaurants` avec mapping (idempotent)
   - `index_restaurant(id, name, address, menu_items)` : indexe/met à jour un document
   - `search_restaurants(query)` : recherche multi-champ avec score de pertinence

**Concepts clés** :
- `mappings` → schéma des champs (contrat du document), `"type": "text"` = champ analysé
- `analyzer: standard` → tokenise par espaces, normalise en minuscules
- `multi_match` → cherche dans plusieurs champs (name, address, menu_items)
- `name^2` → le nom pèse double dans le score de pertinence
- `fuzziness: AUTO` → tolère les fautes de frappe ("piza" → "pizza")
- `index(id=...)` → upsert (insert ou update par id)

**Vérification** :

```bash
# Créer l'index
cd backend && uv run python -c "from resto_api.search import ensure_index; ensure_index(); print('Index créé')"

# Vérifier dans OpenSearch
curl -s http://localhost:9200/_cat/indices?v
# → restaurants visible avec 0 documents
```

**Statut** : ✅ Fait

---

### 8.3 — Indexer à l'écriture

**Problème résolu** : L'index de recherche doit rester synchronisé avec la base de données.

**Ce qui a été fait** :

1. Création de `reindex.py` — script de réindexation complète (full sync) :
   - Lit tous les restaurants + plats depuis PostgreSQL
   - Indexe chaque restaurant dans OpenSearch
   - Utile au premier lancement ou si l'index est corrompu
2. Ajout de `ensure_index()` au démarrage de l'API (après `app = FastAPI(...)`)
3. Indexation automatique dans `main.py` :
   - `create_restaurant` → `index_restaurant(id, name, address, [])` après le cache_delete
   - `create_menu_item` → réindexe le restaurant avec tous ses plats mis à jour
4. Ordre des opérations : `db.commit()` → `cache_delete()` → `index_restaurant()`

**Concepts clés** :
- Source de vérité (PostgreSQL) d'abord, réplicas (cache, index) ensuite
- Réindexation complète = full sync (depuis la source de vérité)
- Indexation incrémentale = à chaque écriture (upsert par id)
- Ajout d'un plat → réindexe le document restaurant entier (un document = un restaurant + ses plats)

**Vérification** :

```bash
# Réindexation complète
cd backend && uv run python -m resto_api.reindex

# Vérifier les documents
curl -s http://localhost:9200/restaurants/_search | python -m json.tool

# Recherche avec faute de frappe
curl -s "http://localhost:9200/restaurants/_search?q=piza" | python -m json.tool
# → trouve quand même "Pizza Margherita" (fuzziness)
```

**Statut** : ✅ Fait

---

### 8.4 — Endpoint de recherche

**Problème résolu** : Le frontend a besoin d'un endpoint pour lancer des recherches textuelles.

**Ce qui a été fait** :

1. Ajout de `search_restaurants` dans les imports de `main.py`
2. Endpoint `GET /search?q=...` — protégé par `get_current_user` (connecté, tout rôle)
3. FastAPI transforme `?q=pizza` en paramètre de fonction automatiquement

**Concepts clés** :
- `q: str` → query parameter, déduit de l'URL par FastAPI
- Protégé par auth (pas de rôle spécifique — tous peuvent chercher)
- Retourne id, score de pertinence, nom, adresse, plats

**Vérification** :

```
# Via Swagger (http://localhost:8000/docs) après authentification
GET /search?q=pizza → [{"id": 1, "score": 0.28, "name": "Chez Luigi", ...}]
```

**Statut** : ✅ Fait

---

### 8.5 — Recherche dans le frontend

**Problème résolu** : Le client doit pouvoir chercher un restaurant ou un plat depuis l'interface web.

**Ce qui a été fait** :

1. Ajout de `searchRestaurants(query)` dans `api.ts` — appelle `GET /search?q=...` avec le token
2. Modification de `RestaurantList.tsx` :
   - States `query` (texte saisi) et `results` (résultats de recherche)
   - Formulaire avec `handleSearch` → appelle l'API, affiche les résultats
   - Bouton « Effacer » → remet la liste complète
   - Affichage du score de pertinence sur les résultats de recherche
3. CSS `.search-form` (flex, input + boutons alignés)

**Concepts clés** :
- `encodeURIComponent(query)` → échappe les caractères spéciaux dans l'URL (même principe que les requêtes SQL paramétrées)
- `displayList = results || restaurants` → affiche les résultats si disponibles, sinon la liste complète
- Score de pertinence visible pour l'utilisateur (transparence du classement)

**Vérification** :

```
# Frontend → page d'accueil
# Taper "pizza" → Chez Luigi avec score
# Taper "piza" (faute) → trouve quand même
# Cliquer "Effacer" → liste complète
```

**Statut** : ✅ Fait

---

### 8.6 — Tests de la recherche

**Problème résolu** : Vérifier que la recherche fonctionne et est protégée par authentification.

**Ce qui a été fait** :

1. Création de `tests/test_search.py` — 2 tests avec mock :
   - `test_search_returns_results` : vérifie que `/search?q=pizza` retourne les résultats attendus
   - `test_search_requires_auth` : vérifie le 401 sans token
2. Utilisation de `patch("resto_api.main.search_restaurants")` → teste sans OpenSearch réel

**Concepts clés** :
- `return_value=mock_results` → le mock retourne directement une liste prédéfinie
- Tester le endpoint, pas le moteur de recherche — le SDK OpenSearch a ses propres tests

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 30 passed (28 existants + 2 search)
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/search.py` | Module OpenSearch — `ensure_index`, `index_restaurant`, `search_restaurants` |
| `backend/src/resto_api/reindex.py` | Réindexation complète PostgreSQL → OpenSearch (batch de rattrapage) |
| `backend/src/resto_api/config.py` | Ajout de `opensearch_url` |
| `backend/src/resto_api/main.py` | Indexation à l'écriture + endpoint `GET /search?q=...` |
| `frontend/src/api.ts` | Fonction `searchRestaurants(query)` |
| `frontend/src/pages/RestaurantList.tsx` | Formulaire de recherche + affichage du score |
| `backend/tests/test_search.py` | 2 tests avec mock : résultats retournés, auth requise |

## Concepts clés à apprendre

- [x] OpenSearch (moteur de recherche, fork Elasticsearch)
- [x] Index et documents JSON
- [x] Full-text search (tokenisation, normalisation, index inversé)
- [x] Score de pertinence
- [x] Synchronisation source de vérité → index de recherche
- [x] opensearch-py (SDK Python)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
