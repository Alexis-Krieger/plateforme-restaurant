# Phase 12 — Exposition réseau (DNS, TLS, Reverse Proxy, Security Headers, WAF)

## Pourquoi cette phase ?

En Phase 10 (Docker Compose) et Phase 11 (Kubernetes), on accède à l'application via `http://localhost`. En production, c'est `https://www.monrestau.com`. Entre les deux, il y a toute une chaîne réseau à mettre en place :

```
Utilisateur → DNS → CDN → WAF → Load Balancer → TLS termination → Reverse Proxy → Application
```

Chaque maillon a un rôle :

| Maillon | Rôle | Analogie intégration |
|---|---|---|
| **DNS** | Traduit un nom (`monrestau.com`) en IP | Registre de services dans un ESB |
| **TLS (HTTPS)** | Chiffre la communication | Comme signer et chiffrer un message EDI |
| **Reverse Proxy** | Point d'entrée unique, route vers les bons services | API Gateway / routeur de flux |
| **Security Headers** | Instructions de sécurité pour le navigateur | Contrat de sécurité du canal |
| **WAF** | Filtre les requêtes malveillantes | Pare-feu applicatif / validation d'entrée |
| **CDN** | Cache les fichiers statiques au plus près de l'utilisateur | Cache distribué (comme Redis, mais pour les fichiers) |

### Ce qu'on va faire en local

On ne peut pas acheter un vrai domaine ni déployer un CDN pour un projet de formation. Mais on peut **simuler toute la chaîne** :

- DNS → fichier `hosts` de Windows
- TLS → certificats locaux avec `mkcert`
- Reverse Proxy + TLS termination → Nginx
- Security Headers → configuration Nginx
- WAF basique → rate limiting Nginx
- CDN → concepts + en-têtes de cache

## Étapes

### 12.1 — La chaîne réseau : du navigateur à l'application

**Objectif** : Comprendre le trajet complet d'une requête HTTPS.

**Statut** : ✅ Fait (couvert progressivement à travers les étapes 12.2 à 12.7)

---

### 12.2 — DNS local avec le fichier hosts

**Objectif** : Accéder à l'application via `resto.local` au lieu de `localhost`.

**Statut** : ✅ Fait (hosts modifié, mais page blanche car Web Crypto API requiert HTTPS → enchaîne avec 12.3)

**Pourquoi** : Le DNS traduit un nom de domaine en adresse IP. En production, c'est un service (Cloudflare, Route53). En local, le fichier `hosts` fait le même travail.

**Vérification** :
```bash
curl http://resto.local/
```

---

### 12.3 — TLS avec mkcert (HTTPS local)

**Objectif** : Passer en HTTPS avec un certificat de confiance local.

**Statut** : ✅ Fait

**Pourquoi** : HTTP envoie tout en clair — mots de passe, tokens JWT, données personnelles. TLS chiffre la communication. Un contrôle de sécurité ne vaut que s'il a été vu échouer : on testera d'abord sans TLS (interception possible), puis avec (interception impossible).

**Ce qu'on a fait** :
- Installé `mkcert` et son autorité de certification locale (`mkcert -install`)
- Généré les certificats `resto.local.pem` et `resto.local-key.pem` dans `certs/`
- Ajouté `certs/` au `.gitignore` racine (clés privées = jamais commitées)

**Vérification** :
```bash
curl https://resto.local/
```

---

### 12.4 — Reverse proxy Nginx avec TLS termination

**Objectif** : Nginx comme point d'entrée unique, gère le TLS et route vers l'API et le frontend.

**Statut** : ✅ Fait

**Pourquoi** : L'application (FastAPI, React) ne devrait pas gérer le TLS elle-même. C'est le rôle du reverse proxy : il déchiffre le HTTPS, puis parle en HTTP simple aux services internes. C'est la « TLS termination ».

```
Client ──HTTPS──→ Nginx ──HTTP──→ API (port 8000)
                       ──HTTP──→ Frontend (port 80)
```

---

### 12.5 — Security headers

**Objectif** : Ajouter les en-têtes de sécurité HTTP recommandés.

**Statut** : ✅ Fait

**Pourquoi** : Les en-têtes de sécurité disent au navigateur comment se comporter. Sans eux, le site est vulnérable à des attaques (clickjacking, XSS, downgrade HTTPS).

En-têtes à configurer :
- `Strict-Transport-Security` (HSTS) : force HTTPS
- `X-Content-Type-Options` : empêche le MIME sniffing
- `X-Frame-Options` : empêche l'iframe (clickjacking)
- `Content-Security-Policy` : contrôle les sources autorisées

---

### 12.6 — Rate limiting (WAF basique)

**Objectif** : Limiter le nombre de requêtes par IP pour se protéger contre les abus.

**Statut** : ✅ Fait

**Pourquoi** : Sans rate limiting, un attaquant peut bombarder l'API de requêtes (brute force, DDoS). C'est la première brique d'un WAF (Web Application Firewall).

**Vérification** : Un test qui envoie 100 requêtes en 10 secondes — les dernières doivent être rejetées (429 Too Many Requests).

---

### 12.7 — CDN et cache (concepts)

**Objectif** : Comprendre le rôle d'un CDN et configurer les en-têtes de cache.

**Statut** : ✅ Fait

**Pourquoi** : Un CDN (Cloudflare, CloudFront) met en cache les fichiers statiques (JS, CSS, images) sur des serveurs proches de l'utilisateur. On ne peut pas simuler un CDN en local, mais on peut configurer les bons en-têtes pour qu'un CDN fonctionne correctement le jour où on en ajoutera un.

---

**Ce qu'on a fait** :
- Créé `nginx/reverse-proxy.conf` : redirection HTTP→HTTPS + proxy vers API, Keycloak et frontend
- Ajouté le service `reverse-proxy` (nginx:alpine) dans `compose.yaml` avec montage des certs et de la config
- Routé Keycloak via Nginx (`/auth/*` → keycloak:8080) avec `KC_HTTP_RELATIVE_PATH`, `KC_PROXY_HEADERS`, `KC_HOSTNAME`
- Mis à jour `keycloak/resto-realm.json` : ajout de `resto.local` dans redirectUris et webOrigins
- Mis à jour `backend/src/resto_api/main.py` : ajout de `resto.local` dans CORS
- Passé le frontend en URLs relatives : `api.ts` → `/api`, `keycloak.ts` → `/auth`, `RestaurantDetail.tsx` → `/api/images/...`, `App.tsx` → `https://resto.local/`
- Ajouté le rafraîchissement automatique du token JWT dans `main.tsx` (`keycloak.updateToken(30)`)

**Vérification** :
- `https://resto.local` → page d'accueil du frontend ✅
- `http://resto.local` → redirection 301 vers HTTPS ✅
- Login/logout Keycloak via `https://resto.local/auth` ✅
- Plus de Mixed Content (tout passe par le reverse proxy) ✅

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `nginx/reverse-proxy.conf` | Config Nginx — TLS termination, proxy API/frontend/Keycloak, security headers, rate limiting |
| `certs/resto.local.pem` | Certificat TLS local (mkcert) — gitignored |
| `certs/resto.local-key.pem` | Clé privée TLS — gitignored |
| `compose.yaml` | Ajout du service `reverse-proxy` (Nginx) avec montage des certs |
| `keycloak/resto-realm.json` | Ajout de `resto.local` dans redirectUris et webOrigins |
| `frontend/src/api.ts` | URLs relatives (`/api`) au lieu de `localhost:8000` |
| `frontend/src/keycloak.ts` | URL relative (`/auth`) au lieu de `localhost:8080` |
| `frontend/src/main.tsx` | Rafraîchissement automatique du token JWT (`updateToken(30)`) |
| `backend/src/resto_api/main.py` | Ajout de `resto.local` dans les origines CORS |

## Erreurs rencontrées

- **Page blanche sur `http://resto.local`** : Web Crypto API (utilisé par Keycloak JS) n'est pas disponible en HTTP sur un domaine non-localhost. Solution : passer en HTTPS avec mkcert + Nginx.
- **Keycloak rejette `resto.local`** : le domaine n'était pas dans les redirectUris du realm. Solution : ajout de `http://resto.local/*` et `https://resto.local/*` dans la config du realm.
- **Keycloak en boucle (Table OFFLINE_USER_SESSION not found)** : `KC_DB: dev-mem` perd les données entre redémarrages. Solution : `docker compose down` puis `docker compose up -d` (pas juste `restart`).
- **Mixed Content** : le frontend appelait `http://localhost:8000` depuis une page HTTPS. Solution : URLs relatives (`/api/...`) qui passent par le reverse proxy.
- **Keycloak redirige vers `localhost:8080`** : Keycloak ne savait pas qu'il était derrière un proxy. Solution : `KC_HOSTNAME`, `KC_PROXY_HEADERS`, `KC_HTTP_RELATIVE_PATH` + route `/auth/` dans Nginx.
- **Token JWT expiré (401)** : le frontend ne rafraîchissait pas le token. Solution : `setInterval` + `keycloak.updateToken(30)` dans `main.tsx`.

## Ce que j'ai appris

- Le navigateur refuse certaines API (Web Crypto) sur HTTP pour les domaines non-localhost — c'est le concept de **Secure Context**
- La **TLS termination** consiste à déchiffrer le HTTPS au niveau du reverse proxy ; les services internes parlent en HTTP simple
- Le `/` à la fin de `proxy_pass` dans Nginx retire le préfixe de la `location` (réécriture d'URL) ; sans `/` le préfixe est conservé
- `mkcert` crée une autorité de certification (CA) locale — les certificats sont de confiance uniquement sur cette machine
- Les **URLs relatives** (`/api/...`) sont résolues par le navigateur en utilisant le domaine de la page actuelle — elles ne fonctionnent que quand tout passe par un point d'entrée unique (reverse proxy)
- Derrière un reverse proxy, Keycloak doit connaître son hostname externe (`KC_HOSTNAME`) et son chemin (`KC_HTTP_RELATIVE_PATH`) pour générer les bonnes URLs de redirection
