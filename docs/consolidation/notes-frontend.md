# Notes consolidation — Frontend

React, TypeScript, Keycloak, pages.

---

## keycloak.ts — Configuration du client d'authentification

```typescript
const keycloak = new Keycloak({
    url: "/auth",
    realm: "resto",
    clientId: "resto-frontend",
});
```

- `url: "/auth"` — Keycloak est derrière Nginx à `/auth` (TLS termination)
- `realm: "resto"` — domaine d'authentification
- `clientId: "resto-frontend"` — client déclaré dans Keycloak (public, car c'est un SPA)
- **Singleton** — une seule instance `keycloak` exportée, réutilisée partout (api.ts, main.tsx, App.tsx)

---

## main.tsx — Point d'entrée (authentification avant affichage)

### Flux d'initialisation

```
Navigateur ouvre resto.local
  --> main.tsx demarre
    --> keycloak.init("login-required")
      --> PAS connecte ? redirige vers page login Keycloak
      --> Connecte ? mount React (App)
        --> setInterval toutes les 10s : updateToken(30)
```

- `onLoad: "login-required"` — si pas de token valide, redirige immédiatement vers Keycloak. React ne s'affiche jamais sans authentification
- `checkLoginIframe: false` — Keycloak peut vérifier la session via un iframe caché. Désactivé ici (simplifie le dev)
- `setInterval` + `updateToken(30)` — toutes les 10 secondes, vérifie si le token expire dans moins de 30 secondes. Si oui, le rafraîchit silencieusement. Si le refresh échoue → re-login
- `createRoot(...).render(...)` — monte React **seulement après** que Keycloak ait confirmé l'authentification

### Analogie intégration

Garde d'entrée — comme un middleware d'authentification sur un flux : rien ne passe tant que le jeton n'est pas validé.

---

## types.ts — Contrat d'interface frontend

Miroir TypeScript des schémas Pydantic du backend :

```
Backend (Python)                    Frontend (TypeScript)
schemas.py                          types.ts
-------------------------------     ----------------------------
RestaurantRead                 <->  interface Restaurant
MenuItemRead                   <->  interface MenuItem
OrderRead                      <->  interface Order
OrderStatus (enum)             <->  type OrderStatus (union)
```

- TypeScript vérifie à la compilation que le frontend utilise les bons champs
- Si le backend ajoute un champ non connu → pas d'erreur
- Si le frontend utilise un champ inexistant → erreur TypeScript
- `image_key: string | null` — un plat peut ne pas avoir de photo

### Analogie intégration

Contrat d'interface — on s'accorde sur la structure des données échangées entre systèmes.

---

## api.ts — Connecteur centralisé vers l'API

Toutes les requêtes HTTP passent par ce fichier. Un seul endroit à modifier si l'URL ou le format change.

### API_BASE = "/api"

Toutes les URL commencent par `/api`. Nginx les aiguille vers FastAPI.

### authHeaders()

Fabrique les en-têtes avec le token JWT Keycloak :
```
{ "Content-Type": "application/json", "Authorization": "Bearer eyJhbG..." }
```

### Les fonctions

| Fonction | Requête | Authentifié ? |
|----------|---------|---------------|
| fetchRestaurants | GET /api/restaurants | Non |
| fetchRestaurant(id) | GET /api/restaurants/:id | Non |
| searchRestaurants(q) | GET /api/search?q=... | Oui (Bearer) |
| fetchMenuItems(id) | GET /api/restaurants/:id/menu-items | Non |
| createOrder(...) | POST /api/orders | Oui (authHeaders) |
| fetchOrders | GET /api/orders | Oui (authHeaders) |
| uploadPhoto(id, file) | POST /api/menu-items/:id/photo | Oui (Bearer) |

Pattern commun : `fetch → check ok → parse JSON → sinon throw Error`.

### Analogie intégration

Connecteur client — comme un "HTTP Output" dans Pentaho, centralisé pour éviter de dupliquer la config de connexion.

---

## App.tsx — Routeur principal (SPA)

### 3 routes

```
URL                        Composant
/                    -->   RestaurantList
/restaurants/:id     -->   RestaurantDetail
/orders              -->   OrderList
*                    -->   "Page non trouvée"
```

- `BrowserRouter` + `Routes` = React Router gère l'URL dans le navigateur (pas de rechargement de page)
- `useParams` dans RestaurantDetail extrait `:id` depuis l'URL
- `keycloak.tokenParsed?.preferred_username` — affiche le nom de l'utilisateur depuis le token JWT
- `keycloak.logout(...)` — déconnexion via Keycloak, redirige vers la page de login

---

## RestaurantList.tsx — Liste des restaurants + recherche

### 2 modes d'affichage

1. Par défaut : `fetchRestaurants()` (PostgreSQL via l'API)
2. Recherche : `searchRestaurants(query)` (OpenSearch via l'API)

```typescript
const displayList = results || restaurants
```

- Si une recherche est active (`results` non null), affiche les résultats OpenSearch
- Sinon, la liste PostgreSQL
- Le bouton "Effacer" remet `results` à null → retour à la liste complète

### useEffect

```typescript
useEffect(() => {
    fetchRestaurants().then(data => setRestaurants(data))
}, [])
```

- S'exécute une seule fois au montage du composant (le `[]` vide = pas de dépendance)
- Charge la liste initiale

### Score de pertinence

- `r.score` — score renvoyé par OpenSearch, affiché seulement pour les résultats de recherche
- Plus le score est élevé, plus le résultat est pertinent

---

## RestaurantDetail.tsx — Détail d'un restaurant + commande

La page la plus riche. 3 fonctions :

### 1. Afficher le restaurant et son menu

```typescript
Promise.all([fetchRestaurant(id), fetchMenuItems(id)])
```

- Charge restaurant + menu **en parallèle** (pas l'un après l'autre)
- `useParams()` extrait l'id depuis l'URL : `/restaurants/3` → id = "3"

### 2. Commander

- Formulaire : nom du client + total calculé automatiquement
- `total = menuItems.reduce((sum, item) => sum + item.price, 0)` — somme des prix du menu
- `createOrder(id, customerName, total)` → POST /api/orders avec authHeaders (JWT)

### 3. Upload de photos (rôle restaurateur uniquement)

```typescript
const isRestaurateur = keycloak.tokenParsed?.realm_access?.roles?.includes("restaurateur")
```

- Si l'utilisateur a le rôle `restaurateur` dans son token JWT → bouton d'upload visible
- Contrôle **cosmétique** — la vraie sécurité est côté API (`require_role`)
- Après upload → recharge le menu (`fetchMenuItems`) pour afficher la nouvelle image

### Affichage des images

```tsx
<img src={`/api/images/${item.image_key}`} alt={item.name} />
```

- Passe par la route proxy de `routers/images.py` → S3/MinIO

---

## OrderList.tsx — Liste des commandes

Le composant le plus simple. Charge les commandes et les affiche.

### Labels de statut

```typescript
const STATUS_LABELS: Record<string, string> = {
    pending: "En attente",
    confirmed: "Confirmée",
    preparing: "En préparation",
    ready: "Prête",
    delivered: "Livrée",
    cancelled: "Annulée",
}
```

- Traduit les codes techniques en libellés humains
- `STATUS_LABELS[order.status] ?? order.status` — affiche le code brut si statut inconnu (`??` = nullish coalescing)

### Analogie intégration

Tableau de bord de suivi — comme un dashboard de monitoring de flux qui affiche l'état de chaque message (en attente, traité, en erreur).
