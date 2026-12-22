# Phase 3 — Authentification (Keycloak, OAuth2, JWT)

**Objectif** : Seuls les utilisateurs authentifiés peuvent passer des commandes. Les rôles (client, restaurateur) déterminent ce qu'on peut faire.

**Pourquoi maintenant** : L'API est ouverte à tous — n'importe qui peut créer, lire, modifier. En intégration, c'est un flux sans contrôle d'accès. Keycloak centralise l'identité : l'API ne gère plus les mots de passe, elle vérifie un jeton signé.

---

## Concepts clés

### OAuth2 — Le protocole d'autorisation

OAuth2 résout un problème d'intégration : **comment un système A (le frontend) peut-il agir au nom d'un utilisateur auprès d'un système B (l'API), sans que B connaisse le mot de passe ?**

La réponse : un **serveur d'autorisation** (Keycloak) délivre un **jeton** (token) après authentification. Le frontend envoie ce jeton à l'API, qui le vérifie sans jamais voir le mot de passe.

```
Utilisateur → Frontend → Keycloak (login) → token JWT
Frontend → API + token → API vérifie le token → accès autorisé
```

### OpenID Connect (OIDC) — L'identité par-dessus OAuth2

OAuth2 gère l'**autorisation** (« a-t-il le droit ? »). OIDC ajoute l'**authentification** (« qui est-il ? ») via un `id_token` qui contient le profil (nom, email, rôles).

### JWT — Le format du jeton

Un JWT (JSON Web Token) est un document JSON **signé** :
- **Header** : algorithme de signature
- **Payload** : données (sub, email, rôles, expiration)
- **Signature** : preuve que Keycloak l'a émis — l'API la vérifie avec la clé publique

Analogie intégration : le JWT est comme un message EDI signé — le récepteur vérifie la signature sans rappeler l'émetteur.

### Keycloak — Le serveur d'identité

Keycloak gère :
- Les **utilisateurs** et leurs **mots de passe**
- Les **rôles** (client, restaurateur, admin)
- La **délivrance de tokens** (OAuth2/OIDC)
- Les **clients** (applications autorisées à demander des tokens)

L'API ne stocke aucun mot de passe — elle fait confiance au JWT signé par Keycloak.

---

## Flux d'une requête authentifiée (bout en bout)

```
┌─────────────┐    1. Login (user/mdp)     ┌──────────────┐
│  Navigateur │ ─────────────────────────► │   Keycloak   │
│             │ ◄───────────────────────── │   (8080)     │
│             │    2. Token JWT signé       │              │
│             │                            │  Clé privée  │──► signe le JWT
└──────┬──────┘                            └──────────────┘
       │
       │ 3. Requête HTTP + header "Authorization: Bearer <token>"
       ▼
┌──────────────┐
│  React SPA   │
│  (5173)      │
│              │
│  keycloak.ts │──► stocke le token en mémoire
│  api.ts      │──► ajoute le Bearer à chaque fetch
│  App.tsx     │──► affiche le nom, bouton déconnexion
└──────┬───────┘
       │
       │ 4. fetch() + Bearer token
       ▼
┌──────────────────────────────────────────────────────┐
│  API FastAPI (8000)                                  │
│                                                      │
│  main.py ──► reçoit la requête                       │
│     │                                                │
│     ▼                                                │
│  auth.py ──► Depends(get_current_user)               │
│     │        ou Depends(require_role("client"))      │
│     │                                                │
│     ├──► _get_jwks() ──► Keycloak /certs (1re fois)  │
│     │                    clé publique en cache        │
│     │                                                │
│     ├──► jwt.decode() ──► vérifie signature + exp    │
│     │                                                │
│     ├──► ✅ Token valide + bon rôle → code métier    │
│     ├──► ❌ Pas de token → 401 Unauthorized          │
│     └──► ❌ Mauvais rôle → 403 Forbidden             │
│                                                      │
│  models.py ──► SQLAlchemy ORM                        │
│  database.py ──► session PostgreSQL                  │
│  config.py ──► database_url + keycloak_url           │
└──────────────────┬───────────────────────────────────┘
                   │
                   │ 5. SQL via psycopg3
                   ▼
            ┌──────────────┐
            │ PostgreSQL   │
            │ resto_db     │
            │ (5432)       │
            └──────────────┘
```

---

## Étapes

### 3.1 — Installer et démarrer Keycloak

**Problème résolu** : On a besoin d'un serveur d'identité. Keycloak est open-source, standard (OAuth2/OIDC), et utilisé en entreprise.

**Ce qui a été fait** :

1. Installation de Docker Desktop pour Windows (nécessite WSL2 / Virtual Machine Platform)
2. Lancement de Keycloak 26.0 en conteneur Docker :
   ```bash
   docker run -d --name keycloak -p 8080:8080 \
     -e KC_BOOTSTRAP_ADMIN_USERNAME=admin \
     -e KC_BOOTSTRAP_ADMIN_PASSWORD=admin \
     quay.io/keycloak/keycloak:26.0 start-dev
   ```
3. Mode `start-dev` : pas de HTTPS requis, base H2 embarquée (suffisant pour le dev)
4. Console admin accessible sur `http://localhost:8080`

**Concepts clés** :
- Docker encapsule Keycloak dans un conteneur isolé — pas besoin d'installer Java
- `-p 8080:8080` redirige le port du conteneur vers la machine hôte
- Les variables `-e` configurent le compte admin au premier démarrage

**Vérification** :

```bash
docker --version          # Docker installé
docker run hello-world    # Docker fonctionne
# http://localhost:8080   # Console Keycloak accessible
```

**Statut** : ✅ Fait

---

### 3.2 — Configurer le realm, le client et les rôles

**Problème résolu** : Keycloak doit connaître notre application (client) et les types d'utilisateurs (rôles).

**Ce qui a été fait** :

1. Création du realm `resto` (espace isolé pour notre application)
2. Création du client `resto-frontend` :
   - Type : OpenID Connect
   - Client authentication : OFF (client public — le frontend ne peut pas garder un secret)
   - Valid redirect URIs : `http://localhost:5173/*`
   - Web origins : `http://localhost:5173`
3. Création des rôles du realm : `client`, `restaurateur`
4. Création d'un utilisateur de test `testclient` (rôle `client`, mot de passe `test1234`)

**Concepts clés** :
- **Realm** = espace isolé (comme un tenant). On ne travaille jamais dans `master`.
- **Client public** = application dont le code est visible (navigateur). Pas de secret.
- **Rôles** = droits sur le contrat d'interface (qui peut faire quoi)
- Le token JWT contient le `sub` (identifiant), les `roles`, l'`exp` (expiration) et l'`iss` (émetteur)

**Vérification** :

```bash
curl -s -X POST "http://localhost:8080/realms/resto/protocol/openid-connect/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "grant_type=password" \
  -d "client_id=resto-frontend" \
  -d "username=testclient" \
  -d "password=test1234" | python -m json.tool
# → JSON avec access_token, refresh_token, token_type: "Bearer"
```

**Statut** : ✅ Fait

---

### 3.3 — Protéger l'API (validation JWT)

**Problème résolu** : Les endpoints sensibles (créer commande, modifier statut) doivent exiger un token valide.

**Ce qui a été fait** :

1. `uv add "python-jose[cryptography]" httpx` — dépendances pour vérifier les JWT
2. Ajout de `keycloak_url` dans `config.py`
3. Création de `auth.py` — module de vérification JWT :
   - `_get_jwks()` : récupère les clés publiques de Keycloak (cache)
   - `get_current_user()` : dépendance FastAPI, vérifie le token, renvoie le payload
   - `require_role()` : fabrique une dépendance qui exige un rôle spécifique
4. Protection des endpoints dans `main.py` via `Depends(get_current_user)` et `Depends(require_role("..."))`

**Endpoints protégés** :

| Endpoint | Protection | Raison |
|----------|-----------|--------|
| `GET /health` | Aucune | Monitoring |
| `GET /restaurants`, `GET /restaurants/{id}` | Aucune | Consultation publique |
| `GET /menu-items` | Aucune | Consultation publique |
| `POST /restaurants`, `POST /menu-items` | `restaurateur` | Gestion du catalogue |
| `POST /orders` | `client` | Seul un client authentifié commande |
| `GET /orders`, `GET /orders/{id}` | Authentifié | Login requis |
| `PATCH /orders/{id}` | `restaurateur` | Gestion des commandes |

**Concepts clés** :
- `Depends()` = injection de dépendances (garde d'entrée avant le code métier)
- Clé publique JWKS récupérée une seule fois puis en cache
- 401 = pas de token / token invalide. 403 = token valide mais rôle insuffisant

**Vérification** (sécurité vue échouer avant de réussir) :

```bash
# Sans token → 401
curl -s http://localhost:8000/orders

# Avec token valide → 200
TOKEN=$(curl -s -X POST "http://localhost:8080/realms/resto/protocol/openid-connect/token" \
  -d "grant_type=password" -d "client_id=resto-frontend" \
  -d "username=testclient" -d "password=test1234" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
curl -s -H "Authorization: Bearer $TOKEN" http://localhost:8000/orders

# Mauvais rôle (client au lieu de restaurateur) → 403
curl -s -X POST http://localhost:8000/restaurants \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Test","address":"123 rue"}'
```

**Statut** : ✅ Fait

---

### 3.4 — Login côté frontend (flux OIDC)

**Problème résolu** : L'utilisateur doit pouvoir se connecter et le frontend doit envoyer le token à chaque requête.

**Ce qui a été fait** :

1. `npm install keycloak-js` — librairie officielle Keycloak pour les SPA
2. Création de `src/keycloak.ts` — configuration du client (url, realm, clientId)
3. Modification de `src/main.tsx` — initialisation Keycloak **avant** le montage de React
   - `onLoad: "login-required"` → redirige vers Keycloak si pas connecté
   - React ne se monte qu'après authentification réussie
4. Modification de `src/api.ts` — ajout de `authHeaders()` qui injecte `Authorization: Bearer <token>`
   - `createOrder` et `fetchOrders` envoient le token (endpoints protégés)
   - `fetchRestaurants`, `fetchRestaurant`, `fetchMenuItems` restent sans token (endpoints publics)

**Concepts clés** :
- Authorization Code Flow : le frontend ne voit jamais le mot de passe, il reçoit un token signé
- `keycloak-js` gère la redirection, l'échange de code et le stockage du token
- Le token est envoyé dans le header `Authorization: Bearer <token>` à chaque requête protégée
- Analogie intégration : handshake d'identité avant l'ouverture du canal de données

**Vérification** :

```bash
# Les 3 services doivent tourner : Keycloak (8080), Backend (8000), Frontend (5173)
# 1. Ouvrir http://localhost:5173 → redirigé vers Keycloak
# 2. Login testclient / test1234 → redirigé vers le frontend
# 3. Flux complet : liste restaurants → menu → commande → historique
```

**Statut** : ✅ Fait

---

### 3.5 — Routes protégées et rôles côté frontend

**Problème résolu** : L'utilisateur est connecté mais l'interface ne le montre pas — pas de nom, pas de déconnexion, pas de distinction de rôle.

**Ce qui a été fait** :

1. Modification de `App.tsx` — affichage du nom de l'utilisateur + bouton déconnexion
   - `keycloak.tokenParsed?.preferred_username` → nom extrait du JWT
   - `keycloak.logout()` → ferme la session Keycloak et redirige
2. Ajout de classes CSS `.nav-links`, `.nav-user`, `.btn-logout` dans `index.css`
3. Fusion du doublon `.nav` dans le CSS, harmonisation des unités en `rem`

**Concepts clés** :
- `keycloak.tokenParsed` = le payload JWT décodé côté frontend (même contenu que jwt.io)
- Déconnexion = Keycloak invalide la session, pas juste un nettoyage local
- L'interface reflète l'identité : le nom est visible, la déconnexion est accessible

**Vérification** :

```
# http://localhost:5173 → nom "testclient" visible dans la nav
# Clic "Déconnexion" → redirigé vers Keycloak login
# Re-login → retour sur le frontend avec le nom affiché
```

**Statut** : ✅ Fait

---

### 3.6 — Tests d'authentification (succès ET échec)

**Problème résolu** : Un contrôle de sécurité ne vaut que s'il a été vu échouer. On teste les cas positifs ET négatifs.

**Ce qui a été fait** :

1. Mise à jour de `conftest.py` :
   - Faux utilisateurs `FAKE_CLIENT` et `FAKE_RESTAURATEUR` (payloads JWT simulés)
   - Helpers `authenticate_as_client()`, `authenticate_as_restaurateur()`, `remove_auth()`
   - Un seul `client` fixture — on change le rôle entre les appels
2. Mise à jour de `test_orders.py` — 15 tests au total :
   - 9 tests métier avec le bon rôle (créer restaurant, menu, commande, etc.)
   - 3 tests sans token → 401 (accès refusé sans identité)
   - 3 tests mauvais rôle → 403 (identifié mais pas le bon rôle)

**Concepts clés** :
- Override de `get_current_user` pour simuler un JWT sans appeler Keycloak → tests autonomes
- Bug corrigé : deux fixtures qui écrivent dans le même dictionnaire d'overrides → ressource partagée
- Solution : un seul client, fonctions helper qui changent le rôle explicitement
- Tests de sécurité négatifs = preuve que le contrôle fonctionne

**Vérification** :

```bash
cd backend && uv run pytest tests/ -v
# → 15 passed
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/auth.py` | Vérification JWT — décode le token, vérifie la signature et les rôles |
| `backend/src/resto_api/config.py` | Ajout de `keycloak_url` |
| `backend/src/resto_api/main.py` | Protection des endpoints avec `Depends(get_current_user)` et `Depends(require_role(...))` |
| `frontend/src/keycloak.ts` | Configuration du client Keycloak JS (url, realm, clientId) |
| `frontend/src/main.tsx` | Initialisation Keycloak avant le montage de React (`login-required`) |
| `frontend/src/api.ts` | Ajout de `authHeaders()` — injecte le Bearer token dans les requêtes |
| `frontend/src/App.tsx` | Affichage du nom utilisateur + bouton déconnexion |
| `backend/tests/conftest.py` | Faux utilisateurs (FAKE_CLIENT, FAKE_RESTAURATEUR) pour les tests |
| `backend/tests/test_orders.py` | 15 tests (9 métier + 3 sans token → 401 + 3 mauvais rôle → 403) |

## Concepts clés à apprendre

- [x] OAuth2 (authorization code flow)
- [x] OpenID Connect (OIDC)
- [x] JWT (structure, signature, vérification)
- [x] Keycloak (realm, client, rôles)
- [x] Protection d'endpoints API (Depends avec vérification JWT)
- [x] Gestion de tokens côté frontend (stockage, envoi automatique)
- [x] Tests de sécurité négatifs (token absent, mauvais rôle → 401/403)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
