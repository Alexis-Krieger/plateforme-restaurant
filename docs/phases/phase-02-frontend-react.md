# Phase 2 — Frontend React / TypeScript

**Objectif** : Une interface web permettant de commander réellement via l'API.

**Pourquoi maintenant** : L'API est fonctionnelle (Phase 1). On a besoin d'un vrai client pour la consommer — curl ne suffit plus. Le frontend est une application indépendante qui parle à l'API via HTTP, comme un système externe en intégration.

---

## Étapes

### 2.1 — Initialiser le projet React avec Vite

**Problème résolu** : On a besoin d'une application frontend avec hot-reload, TypeScript, et un build rapide. Vite remplit ce rôle (l'équivalent d'Uvicorn côté frontend).

**Ce qui a été fait** :

1. Installation de Node.js v26.13.1 + npm 11.20.0
2. `npm create vite@latest frontend -- --template react-ts` → projet React + TypeScript
3. Linter choisi : Oxlint (rapide, simple)
4. `npm install` → dépendances installées
5. `npm run dev` → serveur de dev sur `http://localhost:5173`

**Fichiers clés** :
- `src/App.tsx` : composant racine de l'application
- `src/main.tsx` : point d'entrée (monte App dans le DOM)
- `vite.config.ts` : configuration Vite
- `tsconfig.json` : configuration TypeScript
- `package.json` : dépendances et scripts (comme `pyproject.toml` côté Python)

**Vérification** :

```bash
cd frontend && npm run dev
# Ouvrir http://localhost:5173 → page "Get started" avec compteur
```

**Statut** : ✅ Fait

---

### 2.2 — Comprendre la structure React et créer les types

**Problème résolu** : Le frontend a besoin de connaître la forme des données renvoyées par l'API. Les types TypeScript jouent le même rôle que les schémas Pydantic côté backend — contrat d'interface côté client.

**Ce qui a été fait** :

1. Création de `src/types.ts` — types miroirs des schémas Pydantic (Restaurant, MenuItem, Order, OrderStatus)
2. Création de `src/api.ts` — connecteur centralisé vers l'API (toutes les fonctions fetch au même endroit)

**Concepts clés** :
- Types TypeScript = contrat d'interface côté frontend
- Module API centralisé = un seul point à modifier si l'URL ou le contrat change
- `API_BASE` = unique source de vérité pour l'URL du backend

**Statut** : ✅ Fait

---

### 2.3 — Page liste des restaurants

**Problème résolu** : Afficher les données de l'API dans le navigateur. Résoudre le CORS (sécurité navigateur qui bloque les appels cross-origin).

**Ce qui a été fait** :

1. Ajout du middleware CORS dans `main.py` (autorise `localhost:5173`)
2. Remplacement de `App.tsx` — composant qui charge et affiche la liste des restaurants
3. Gestion des 3 états : chargement, erreur, données

**Concepts clés** :
- `useState` = état réactif (la page se met à jour quand les données changent)
- `useEffect` = effet de bord au chargement (appel API)
- CORS = sécurité navigateur, le backend doit autoriser explicitement le frontend
- Pattern loading/error/data = les 3 états d'un message en intégration

**Vérification** :

```bash
# Backend : cd backend && uv run resto-api
# Frontend : cd frontend && npm run dev
# Navigateur : http://localhost:5173 → liste des restaurants affichée
```

**Statut** : ✅ Fait

---

### 2.4 — Navigation, pages restaurant et commandes

**Problème résolu** : Une seule page ne suffit pas — il faut naviguer entre la liste des restaurants, le détail d'un restaurant (menu + commande) et l'historique des commandes. React Router gère la navigation côté navigateur sans rechargement de page (SPA).

**Ce qui a été fait** :

1. `npm install react-router-dom` — routeur côté navigateur
2. Création de `src/pages/RestaurantList.tsx` — liste cliquable des restaurants
3. Création de `src/pages/RestaurantDetail.tsx` — menu + formulaire de commande
4. Création de `src/pages/OrderList.tsx` — historique avec libellés de statut
5. Remplacement de `App.tsx` — routeur principal avec barre de navigation

**Routes** :

| URL | Composant | Fonction |
|---|---|---|
| `/` | `RestaurantList` | Liste des restaurants (cliquables) |
| `/restaurants/:id` | `RestaurantDetail` | Menu + formulaire de commande |
| `/orders` | `OrderList` | Historique des commandes + statut |

**Concepts clés** :
- `BrowserRouter` / `Routes` / `Route` = aiguillage URL → composant (comme les routes FastAPI côté navigateur)
- `Link` = navigation sans rechargement de page
- `useParams()` = extraction du paramètre `:id` depuis l'URL
- `Promise.all()` = chargement parallèle (restaurant + menu en même temps)
- Formulaire contrôlé (`useState` + `onChange`) = React gère la valeur du champ

**Vérification** :

```bash
# Backend : cd backend && uv run resto-api
# Frontend : cd frontend && npm run dev
# Flux complet testé : liste → clic restaurant → menu → commande → historique
```

**Statut** : ✅ Fait

---

### 2.5 — Gestion des erreurs et validation

**Problème résolu** : L'utilisateur doit avoir un retour clair quand quelque chose ne va pas — URL inexistante, formulaire incomplet, erreur réseau.

**Ce qui a été fait** :

1. Route 404 (`path="*"`) dans `App.tsx` → "Page non trouvée." pour toute URL invalide
2. Validation du formulaire dans `RestaurantDetail.tsx` → message rouge si le nom est vide
3. Chaque page gère déjà les 3 états : loading, error, données

**Concepts clés** :
- Route wildcard `*` = attrape-tout pour les URLs non définies
- Validation côté client = premier filtre avant l'envoi à l'API (le backend revalide de son côté)
- Pattern loading/error/data appliqué systématiquement

**Statut** : ✅ Fait

---

### 2.6 — CSS et responsive

**Problème résolu** : Les styles inline ne sont pas maintenables et ne gèrent pas le responsive. On les remplace par un fichier CSS avec des classes et des media queries.

**Ce qui a été fait** :

1. Remplacement de `index.css` — reset, classes réutilisables (.card, .nav, .menu-item, .order-form), media query pour tablette/mobile
2. Mise à jour des 4 composants — remplacement des `style={{}}` inline par des `className`

**Concepts clés** :
- Séparation style / logique (CSS externe vs inline)
- Classes réutilisables = cohérence visuelle
- Media queries = adaptation selon la taille d'écran
- Mobile-first : le formulaire s'empile en colonne sur mobile, s'aligne en ligne sur tablette+

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `frontend/src/types.ts` | Types TypeScript — miroir des schémas Pydantic (contrat client) |
| `frontend/src/api.ts` | Connecteur API centralisé — toutes les fonctions fetch |
| `frontend/src/App.tsx` | Composant racine — routeur principal + barre de navigation |
| `frontend/src/main.tsx` | Point d'entrée — monte React dans le DOM |
| `frontend/src/pages/RestaurantList.tsx` | Page liste des restaurants (cliquables) |
| `frontend/src/pages/RestaurantDetail.tsx` | Page détail — menu + formulaire de commande |
| `frontend/src/pages/OrderList.tsx` | Page historique des commandes + statut |
| `frontend/src/index.css` | Styles CSS — reset, classes réutilisables, responsive |
| `backend/src/resto_api/main.py` | Ajout du middleware CORS (autorise le frontend) |

## Concepts clés appris

- [x] Composants React (découpage en briques réutilisables)
- [x] Hooks (useState, useEffect)
- [x] TypeScript (typage des données API)
- [x] Appels HTTP vers l'API (fetch)
- [x] Navigation (React Router)
- [x] Gestion des états de chargement et d'erreur
- [x] Responsive design (CSS + media queries)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
