# Phase 5 — Stockage objet (S3)

**Objectif** : Permettre aux restaurateurs d'uploader des photos de leurs plats, stockées dans un service S3-compatible, et les afficher dans le frontend.

**Pourquoi maintenant** : Les fichiers binaires (images, PDF) ne se stockent pas en base de données. Le stockage objet est le standard pour ça — accessible via HTTP, scalable, et compatible S3 (contrat d'interface universel).

**Analogie intégration** : répertoire de fichiers partagé entre systèmes, accessible via une API standard. PostgreSQL garde les métadonnées (quel fichier, pour quel restaurant), S3 garde le fichier lui-même.

---

## Concepts clés

### S3 — Le standard du stockage objet

S3 (Simple Storage Service) est une API inventée par AWS qui est devenue un **standard de fait**. Comme REST pour les API, S3 est le contrat d'interface universel pour le stockage de fichiers.

Concepts :
- **Bucket** = un conteneur de fichiers (comme un dossier racine)
- **Object** = un fichier (clé + contenu + métadonnées)
- **Key** = le chemin du fichier dans le bucket (ex: `restaurants/42/photo.jpg`)

### S3Mock — S3 en local

Adobe S3Mock implémente l'API S3. Le code qui parle à S3Mock fonctionnera tel quel avec AWS S3 en production — seule l'URL change. (MinIO, ancienne alternative populaire, est devenu payant en 2026.)

### Séparation données / fichiers

```
PostgreSQL : menu_item.image_key = "menu/42/pizza.jpg"  (métadonnée)
S3Mock     : le fichier pizza.jpg lui-même               (binaire)
```

---

## Étapes

### 5.1 — Installer et démarrer un stockage S3

**Problème résolu** : On a besoin d'un stockage objet S3-compatible en local.

**Ce qui a été fait** :

1. MinIO est devenu payant (AIStor) → image Docker retirée
2. LocalStack exige aussi une licence (auth token) depuis 2026
3. Solution : **Adobe S3Mock** — serveur S3 léger, gratuit, open-source, sans inscription
   ```bash
   docker run -d --name s3mock -p 9090:9090 -p 9191:9191 adobe/s3mock
   ```
4. Création du bucket `resto-images` :
   ```bash
   curl -s -X PUT http://localhost:9090/resto-images
   ```

**Concepts clés** :
- S3 est un **contrat d'interface** (API standard) — le code fonctionne quel que soit le serveur (S3Mock, MinIO, AWS S3)
- Port 9090 = API S3 (HTTP), port 9191 = HTTPS
- S3Mock répond en XML (format S3 natif)

**Vérification** :

```bash
curl -s http://localhost:9090
# → XML avec <Name>resto-images</Name>
```

**Statut** : ✅ Fait

---

### 5.2 — Connecter l'API à S3

**Problème résolu** : L'API doit pouvoir uploader et récupérer des fichiers dans S3.

**Ce qui a été fait** :

1. `uv add boto3` — SDK Python officiel pour S3 (même librairie qu'avec AWS en production)
2. Ajout de `s3_url` et `s3_bucket` dans `config.py`
3. Création de `storage.py` — module S3 avec 3 fonctions :
   - `upload_file(key, data, content_type)` : envoie un fichier dans le bucket
   - `get_file(key)` : récupère un fichier (contenu + content_type)
   - `delete_file(key)` : supprime un fichier

**Concepts clés** :
- boto3 = SDK officiel AWS pour Python, fonctionne avec tout serveur S3-compatible
- `endpoint_url` = seul paramètre qui change entre S3Mock (`localhost:9090`) et AWS S3
- `aws_access_key_id="test"` — S3Mock n'a pas d'auth, mais boto3 exige des credentials
- Même architecture que `cache.py` : un connecteur fin qui isole le détail technique

**Vérification** :

```bash
cd backend && uv run python -c "from resto_api.storage import s3_client, BUCKET; print(s3_client.list_objects_v2(Bucket=BUCKET))"
# → dict avec 'Name': 'resto-images', KeyCount: 0
```

**Statut** : ✅ Fait

---

### 5.3 — Endpoint d'upload de photos

**Problème résolu** : Les restaurateurs doivent pouvoir ajouter une photo à un article du menu.

**Ce qui a été fait** :

1. `uv add python-multipart` — nécessaire pour le parsing `multipart/form-data` (fichiers uploadés)
2. Ajout de la colonne `image_key` (nullable) dans le modèle `MenuItem` + migration Alembic
3. Nouvel endpoint `POST /menu-items/{item_id}/photo` :
   - Protégé par `require_role("restaurateur")`
   - Vérifie que l'article existe (sinon 404)
   - Clé S3 hiérarchique : `menu/{restaurant_id}/{item_id}/{nom_fichier}`
   - Upload dans S3 via `upload_file()`, puis sauvegarde de la clé en base

**Concepts clés** :
- `UploadFile` (FastAPI) = paramètre qui reçoit un fichier binaire via `multipart/form-data`
- Séparation métadonnées/fichiers : PostgreSQL stocke la *clé*, S3 stocke le *binaire*
- La clé S3 est organisée comme un chemin de fichiers (facile à retrouver et purger)

**Vérification** :

```bash
# Obtenir un token restaurateur
curl -s -X POST http://localhost:8080/realms/resto/protocol/openid-connect/token \
  -d "client_id=resto-frontend" -d "grant_type=password" \
  -d "username=testrestaurateur" -d "password=testrestaurateur" | python -m json.tool

# Uploader une image
curl -X POST http://localhost:8000/menu-items/1/photo \
  -H "Authorization: Bearer <TOKEN>" -F "file=@chemin/image.jpg"
# → {"image_key": "menu/1/1/image.jpg"}
```

**Statut** : ✅ Fait

---

### 5.4 — Servir les images au frontend

**Problème résolu** : Le navigateur doit pouvoir afficher les photos des plats.

**Ce qui a été fait** :

1. Nouvel endpoint `GET /images/{path:path}` — proxy transparent vers S3 :
   - Lit le fichier depuis S3 via `get_file()`
   - Retourne le contenu brut avec le bon `Content-Type`
   - Retourne 404 si l'image n'existe pas
2. Endpoint public (pas d'auth) — les images doivent être accessibles à tous

**Concepts clés** :
- Proxy S3 : l'API fait passe-plat entre le navigateur et le stockage (S3Mock n'est pas exposé)
- `{path:path}` = capture de chemin complet (avec les `/`) dans FastAPI
- `Response(content=data, media_type=content_type)` = réponse binaire brute (pas du JSON)

**Vérification** :

```bash
curl -s http://localhost:8000/images/menu/1/1/image.jpg -o /tmp/result.jpg
# Ou ouvrir http://localhost:8000/images/menu/1/1/image.jpg dans le navigateur
```

**Statut** : ✅ Fait

---

### 5.5 — Intégration frontend (upload + affichage)

**Problème résolu** : L'interface doit permettre d'uploader et d'afficher les photos.

**Ce qui a été fait** :

1. Ajout de `image_key: string | null` dans `types.ts` (type `MenuItem`)
2. Ajout de `image_key: str | None` dans `schemas.py` (schéma `MenuItemRead`) — sans ça, l'API ne renvoyait pas le champ
3. Affichage conditionnel de l'image dans `RestaurantDetail.tsx` (`{item.image_key && <img>}`)
4. Fonction `uploadPhoto()` dans `api.ts` — envoie un `FormData` (pas de `Content-Type` manuel)
5. Bouton d'upload visible uniquement pour les restaurateurs (`isRestaurateur` via `keycloak.tokenParsed`)
6. Invalidation du cache Redis dans l'endpoint d'upload (`cache_delete`)

**Concepts clés** :
- `FormData` = le navigateur construit le `multipart/form-data` automatiquement (ne pas mettre `Content-Type` manuellement)
- Affichage conditionnel par rôle : le frontend masque (confort), le backend vérifie (sécurité)
- Le schéma Pydantic (`MenuItemRead`) est le contrat d'interface — un champ absent du schéma n'est pas renvoyé

**Statut** : ✅ Fait

---

### 5.6 — Tests du stockage objet

**Problème résolu** : Vérifier que l'upload, le stockage et la récupération fonctionnent.

**Ce qui a été fait** :

1. Création de `tests/test_storage.py` — 5 tests :
   - `test_upload_photo` : upload OK par un restaurateur, clé S3 retournée
   - `test_serve_image` : `GET /images/{key}` retourne le fichier uploadé
   - `test_serve_image_not_found` : image inexistante → 404
   - `test_upload_requires_restaurateur` : rôle client → 403
   - `test_upload_without_auth` : sans token → 401

**Concepts clés** :
- `files={"file": ("nom.jpg", b"contenu", "type/mime")}` — simule un upload multipart sans vrai fichier
- On vérifie l'aller-retour complet : upload → récupération → mêmes octets
- Tests de sécurité : vérifier que l'accès est refusé (le contrôle qui n'a pas été vu échouer ne vaut rien)

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 24 passed (19 existants + 5 storage)
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/storage.py` | Module S3 — `upload_file`, `get_file`, `delete_file` via boto3 |
| `backend/src/resto_api/config.py` | Ajout de `s3_url` et `s3_bucket` |
| `backend/src/resto_api/models.py` | Ajout colonne `image_key` (nullable) sur MenuItem |
| `backend/src/resto_api/schemas.py` | Ajout `image_key` dans MenuItemRead |
| `backend/src/resto_api/main.py` | Endpoints `POST /menu-items/{id}/photo` et `GET /images/{path}` |
| `frontend/src/api.ts` | Fonction `uploadPhoto()` (FormData) |
| `frontend/src/pages/RestaurantDetail.tsx` | Affichage image + bouton upload (restaurateur) |
| `backend/tests/test_storage.py` | 5 tests : upload OK, serve, 404, rôle 403, sans auth 401 |

## Concepts clés à apprendre

- [x] S3 (bucket, object, key)
- [x] S3Mock (S3 en local, Adobe S3Mock)
- [x] Upload de fichiers (multipart/form-data)
- [x] Séparation métadonnées (DB) / fichiers (S3)
- [x] Proxy pour servir les fichiers
- [x] boto3 (SDK Python pour S3)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
