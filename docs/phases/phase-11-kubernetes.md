# Phase 11 — Kubernetes

## Pourquoi cette phase ?

En Phase 10, Docker Compose orchestre nos 12 services sur **une seule machine**. Ça suffit pour le développement, mais en production on a besoin de :

- **Scalabilité** : lancer 5 réplicas de l'API si la charge augmente
- **Auto-réparation** : si un conteneur plante, le relancer automatiquement (Docker Compose le fait avec `restart`, mais de façon basique)
- **Mises à jour sans coupure** : déployer une nouvelle version sans interrompre le service (rolling update)
- **Configuration déclarative** : décrire l'état souhaité, et laisser le système s'en occuper

Kubernetes (K8s) est l'orchestrateur standard de l'industrie. C'est le passage naturel après Docker Compose.

### Analogie avec l'intégration

| Concept K8s | Équivalent intégration |
|---|---|
| Manifeste YAML (état déclaratif) | Contrat d'interface — tu déclares ce que tu veux, le système s'adapte |
| Self-healing (redémarrage auto) | Rejeu automatique d'un flux en erreur |
| Rolling update | Bascule progressive entre deux versions d'un connecteur |
| Service (DNS interne) | Registre de services dans un ESB |
| ConfigMap / Secret | Propriétés externalisées par environnement |

## Concepts clés

| Objet | Rôle |
|---|---|
| **Pod** | Plus petite unité déployable — un ou plusieurs conteneurs qui partagent réseau et stockage |
| **Deployment** | Gère N réplicas d'un Pod, assure les mises à jour progressives |
| **Service** | Point d'accès réseau stable vers un ensemble de Pods (DNS interne) |
| **ConfigMap** | Configuration non sensible (URLs, noms de bases) injectée dans les Pods |
| **Secret** | Configuration sensible (mots de passe) — encodé base64, pas chiffré par défaut |
| **Namespace** | Isolation logique — comme un dossier pour regrouper les ressources |
| **PersistentVolumeClaim (PVC)** | Demande de stockage persistant (pour PostgreSQL, etc.) |
| **StatefulSet** | Comme un Deployment, mais pour les services avec état (bases de données) |
| **Ingress** | Point d'entrée HTTP externe, routage par URL/host |

## Outillage

- **minikube** : cluster Kubernetes local, un seul nœud, idéal pour apprendre
- **kubectl** : CLI pour interagir avec le cluster (comme `docker` mais pour K8s)

## Étapes

### 11.1 — Installer minikube et kubectl

**Objectif** : Avoir un cluster Kubernetes local fonctionnel.

**Statut** : ✅ Fait

**Concepts** : minikube crée une VM (ou utilise Docker) qui simule un nœud Kubernetes. kubectl est le client qui envoie des commandes au cluster.

**Vérification** :
```bash
minikube version
kubectl version --client
minikube start
kubectl get nodes   # Un nœud "minikube" en status Ready
```

---

### 11.2 — Namespace et premier Deployment

**Objectif** : Créer un namespace `resto` et déployer un premier Pod.

**Statut** : ✅ Fait

**Pourquoi** : Un namespace isole nos ressources. On commence par quelque chose de simple avant d'attaquer les vrais services.

**Fichiers à créer** :
- `k8s/namespace.yaml`
- `k8s/api-deployment.yaml` (version minimale)

**Vérification** :
```bash
kubectl get namespaces          # "resto" apparaît
kubectl get pods -n resto       # Le Pod de l'API tourne
```

---

### 11.3 — Services Kubernetes et accès réseau

**Objectif** : Exposer l'API et le frontend via des Services Kubernetes.

**Statut** : ✅ Fait (API exposée en NodePort:30080, migrations Alembic exécutées, Swagger accessible)

**Pourquoi** : Un Pod a une IP éphémère. Un Service donne un DNS stable (`api.resto.svc.cluster.local`) et fait du load-balancing entre les réplicas.

**Fichiers à créer** :
- `k8s/api-service.yaml`
- `k8s/frontend-deployment.yaml`
- `k8s/frontend-service.yaml`

**Vérification** :
```bash
kubectl get services -n resto
minikube service api -n resto --url   # URL accessible depuis le navigateur
```

---

### 11.4 — PostgreSQL avec StatefulSet et PVC

**Objectif** : Déployer PostgreSQL avec du stockage persistant.

**Statut** : ✅ Fait (réalisé avant 11.3, l'API avait besoin de sa base)

**Pourquoi** : Un Deployment classique ne garantit pas l'ordre de démarrage ni l'identité stable du Pod. PostgreSQL a besoin d'un stockage qui survit aux redémarrages → StatefulSet + PersistentVolumeClaim.

**Fichiers à créer** :
- `k8s/postgres-statefulset.yaml`
- `k8s/postgres-service.yaml`

**Vérification** :
```bash
kubectl get statefulsets -n resto
kubectl get pvc -n resto            # Volume "Bound"
kubectl exec -it postgres-0 -n resto -- psql -U resto_app -d resto_db -c "SELECT 1"
```

---

### 11.5 — ConfigMaps et Secrets

**Objectif** : Externaliser la configuration de l'API dans des objets Kubernetes.

**Statut** : ✅ Fait

**Pourquoi** : En Phase 10, les variables d'environnement sont dans `compose.yaml`. En K8s, on sépare la configuration (ConfigMap) des secrets (Secret). Même principe que les fichiers de propriétés par environnement en intégration.

**Fichiers à créer** :
- `k8s/api-configmap.yaml` (URLs, noms de bases)
- `k8s/api-secret.yaml` (mots de passe — base64)

**Vérification** :
```bash
kubectl get configmaps -n resto
kubectl get secrets -n resto
kubectl describe pod <api-pod> -n resto   # Les env vars sont injectées
```

---

### 11.6 — Services d'infrastructure (Redis, Keycloak)

**Objectif** : Déployer les services d'infrastructure essentiels.

**Statut** : ✅ Fait (Redis, OpenSearch, Kafka, RabbitMQ déployés — Keycloak, S3Mock, MailHog reportés)

**Pourquoi** : L'API a besoin de Redis (cache), Keycloak (auth) et PostgreSQL pour fonctionner. Les autres services (RabbitMQ, Kafka, OpenSearch) seront ajoutés si le temps le permet.

**Fichiers à créer** :
- `k8s/redis-deployment.yaml`
- `k8s/redis-service.yaml`
- `k8s/keycloak-deployment.yaml`
- `k8s/keycloak-service.yaml`

---

### 11.7 — Ingress : point d'entrée unique

**Objectif** : Router le trafic HTTP vers le frontend et l'API via un seul point d'entrée.

**Statut** : ✅ Fait (Ingress + Keycloak déployé + frontend déployé, 3 tunnels pour le dev local)

**Pourquoi** : Sans Ingress, chaque Service a sa propre URL/port. Avec un Ingress, on a un seul point d'entrée : `/api/*` → API, `/*` → frontend. Comme un reverse proxy (Nginx en Phase 10), mais géré par Kubernetes.

**Fichiers à créer** :
- `k8s/ingress.yaml`

**Vérification** :
```bash
minikube addons enable ingress
kubectl get ingress -n resto
# Accéder à http://<minikube-ip>/ dans le navigateur
```

---

### 11.8 — Scaling et self-healing

**Objectif** : Tester le scaling horizontal et l'auto-réparation.

**Statut** : ✅ Fait

**Pourquoi** : C'est LA raison d'être de Kubernetes. On va voir concrètement ce qui se passe quand on scale et quand un Pod meurt.

**Vérification** :
```bash
# Scaling
kubectl scale deployment api --replicas=3 -n resto
kubectl get pods -n resto                        # 3 pods API

# Self-healing : tuer un pod
kubectl delete pod <api-pod-name> -n resto
kubectl get pods -n resto                        # Un nouveau pod remplace l'ancien
```

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `k8s/namespace.yaml` | Namespace `resto` — isolation logique des ressources |
| `k8s/api-deployment.yaml` | Deployment de l'API (réplicas, image, env vars) |
| `k8s/api-service.yaml` | Service exposant l'API (NodePort:30080) |
| `k8s/api-configmap.yaml` | Configuration non sensible (URLs des services) |
| `k8s/api-secret.yaml` | Secrets encodés base64 (mots de passe) |
| `k8s/postgres-statefulset.yaml` | StatefulSet PostgreSQL + PVC (stockage persistant) |
| `k8s/postgres-service.yaml` | Service PostgreSQL (ClusterIP interne) |
| `k8s/redis-deployment.yaml` | Deployment Redis |
| `k8s/redis-service.yaml` | Service Redis |
| `k8s/frontend-deployment.yaml` | Deployment du frontend Nginx |
| `k8s/frontend-service.yaml` | Service frontend |
| `k8s/ingress.yaml` | Point d'entrée HTTP — routage `/api/*` → API, `/*` → frontend |

## Erreurs rencontrées

- **`ErrImageNeverPull`** : l'image `resto-frontend:local` n'avait pas été chargée dans minikube. Fix : `minikube image load <image>`
- **Kafka `CrashLoopBackOff`** : le Service Kafka n'exposait que le port 9092, mais le controller KRaft communique sur le port 9093. En Docker Compose tous les ports sont ouverts entre conteneurs ; en K8s il faut les déclarer. Fix : ajouter le port 9093 au Service
- **API `CrashLoopBackOff`** : `ensure_index()` (OpenSearch) plante au démarrage quand OpenSearch n'est pas encore là. Le self-healing finit par résoudre après plusieurs restarts
- **Frontend « fail to fetch »** : `api.ts` appelle `localhost:8000`, pas accessible dans le cluster. Fix : `kubectl port-forward service/api 8000:8000`
- **Keycloak « connection refused »** : même problème — `keycloak.ts` pointe vers `localhost:8080`. Fix : `kubectl port-forward service/keycloak 8080:8080`
- **Machine saturée** : 9 services dans minikube (7.5 Go RAM) → lenteur et crashs. Limitation du dev local, pas de Kubernetes
- **`eval $(minikube docker-env)` échoue sur Windows** : SSH agent non supporté. Fix : `docker build` + `minikube image load`

## Ce que j'ai appris

- **Pod, Deployment, StatefulSet** : Pod = conteneur, Deployment = gestion des réplicas stateless, StatefulSet = gestion des services avec état (nom stable + volume dédié)
- **Service** : donne un DNS stable aux Pods. Types : ClusterIP (interne), NodePort (accès externe), LoadBalancer (cloud)
- **ConfigMap vs Secret** : même concept (clé/valeur), Secret pour les données sensibles. Injectables comme env vars (`envFrom`) ou comme fichiers (`volumeMounts`)
- **Ingress** : reverse proxy déclaratif, routage par URL. Nécessite un Ingress Controller (addon minikube)
- **Self-healing** : un Pod supprimé est recréé automatiquement pour maintenir le nombre de réplicas souhaité
- **Scaling** : `kubectl scale --replicas=N` ajoute/supprime des Pods instantanément
- **Différence Docker Compose vs K8s** : Compose ouvre tous les ports entre conteneurs automatiquement ; K8s demande d'être explicite (Service + ports). Compose monte des fichiers locaux ; K8s utilise des ConfigMaps
- **Tunnels en dev local** : `minikube tunnel` pour l'Ingress, `kubectl port-forward` pour les Services individuels. En production, remplacés par un vrai DNS + Load Balancer
