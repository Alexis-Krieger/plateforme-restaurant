# Phase 20 — Déploiement Cloud (AWS ECS)

## Pourquoi cette phase ?

L'infrastructure existe (phase 19), mais rien ne tourne dessus. Cette phase déploie la plateforme restaurant sur AWS, accessible sur internet avec un vrai domaine HTTPS. Le pipeline CI/CD est étendu pour déployer automatiquement à chaque push.

### Analogie intégration

C'est la mise en production du flux. Tout ce qu'on a fait en local (Docker Compose = maquette) passe en cloud (AWS = production). Le pipeline CI/CD est le connecteur qui relie le code au déploiement — chaque commit déclenche le flux complet : tests → build → push → déploiement.

## Stack

| Outil | Rôle |
|---|---|
| **ECS Fargate** | Conteneur managé — pas de serveur à gérer |
| **ALB** | Load balancer — distribue le trafic, termine le TLS |
| **ECR** | Registre d'images Docker privé |
| **RDS PostgreSQL** | Base de données managée (créée en phase 19) |
| **ElastiCache Redis** | Cache managé (créé en phase 19) |
| **ACM** | Certificat TLS gratuit |
| **CloudWatch** | Logs et métriques |
| **GitHub Actions** | Pipeline CI/CD étendu |

## Flux global

```
Git push ──GitHub Actions──▶ Tests ──▶ Build ──▶ Push ECR ──▶ Deploy ECS ──▶ 🌐 HTTPS
                               CI        image     registre      prod        accessible
```

## Étapes

### 20.1 — Dockerfile de production

**Objectif** : Optimiser l'image Docker pour la production.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Multi-stage build : étape build (dépendances) + étape runtime (image slim)
- User non-root dans le conteneur
- `.dockerignore` pour exclure les fichiers inutiles
- Vérifier que l'image fait moins de 200 Mo

---

### 20.2 — Push sur ECR

**Objectif** : Publier l'image sur le registre privé AWS.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `aws ecr get-login-password` pour s'authentifier
- `docker build`, `docker tag`, `docker push` vers le repository ECR (créé en phase 19)
- Vérifier que l'image apparaît dans la console ECR

---

### 20.3 — Task Definition ECS

**Objectif** : Déclarer le conteneur dans ECS.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Terraform (ou console) : task definition avec l'image ECR
- Ports, variables d'environnement, limites CPU/RAM
- Health check : `/health` sur le port 8000
- Log driver : `awslogs` → CloudWatch

**Analogie intégration** : la task definition est le contrat de déploiement — comme une fiche de configuration de service dans un ESB.

---

### 20.4 — Service ECS Fargate

**Objectif** : Lancer le conteneur sur Fargate.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Terraform : ECS service avec Fargate launch type
- Nombre de tâches : 1 (minimum pour commencer)
- Sous-réseau privé, security group (depuis phase 19)
- Vérifier que la tâche démarre et que le health check passe

---

### 20.5 — Load Balancer (ALB)

**Objectif** : Exposer l'API derrière un load balancer.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Terraform : Application Load Balancer dans les sous-réseaux publics
- Target group pointant vers le service ECS (port 8000)
- Listener HTTPS (port 443) avec certificat ACM
- Redirect HTTP (80) → HTTPS (443)

**Analogie intégration** : l'ALB est l'équivalent cloud du reverse proxy Nginx de la phase 12 — point d'entrée unique, terminaison TLS, distribution du trafic.

---

### 20.6 — Certificat TLS (ACM)

**Objectif** : Obtenir un certificat HTTPS gratuit.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Terraform : certificat ACM pour le domaine
- Validation DNS (ajouter un CNAME dans le DNS)
- Attacher le certificat au listener ALB

---

### 20.7 — DNS (optionnel)

**Objectif** : Pointer un domaine vers l'ALB.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Acheter un domaine (~3-10 €/an) ou utiliser un sous-domaine gratuit
- Route53 ou Cloudflare : enregistrement A/CNAME vers l'ALB
- Vérifier l'accès : `https://resto.example.com/health`

---

### 20.8 — Injection des secrets

**Objectif** : Passer les secrets au conteneur sans les mettre dans le code.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- AWS Secrets Manager : mot de passe DB, clés API
- Référencer les secrets dans la task definition ECS
- Vérifier que le conteneur démarre avec les bonnes variables d'environnement
- Vérifier qu'aucun secret n'apparaît dans les logs CloudWatch

**Sécurité** : le test qui échoue — rechercher dans les logs CloudWatch si un secret apparaît en clair.

---

### 20.9 — Pipeline CI/CD complet

**Objectif** : Déployer automatiquement à chaque push sur main.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Étendre `.github/workflows/ci.yml` : tests → build → push ECR → deploy ECS
- Configurer les secrets GitHub : `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`
- Stratégie de déploiement : rolling update (ou blue/green)
- Pousser un commit, vérifier que le déploiement se fait automatiquement

---

### 20.10 — Logs (CloudWatch)

**Objectif** : Centraliser les logs du conteneur.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Vérifier que les logs JSON (depuis la phase 14) arrivent dans CloudWatch
- Créer un log group dédié, configurer la rétention
- Créer un filtre de métrique : compter les erreurs 5xx

---

### 20.11 — Monitoring et alertes

**Objectif** : Surveiller la santé de l'API en production.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- CloudWatch dashboard : CPU, mémoire, latence, requêtes, erreurs 5xx
- Alertes : notification si erreurs 5xx > seuil ou si CPU > 80%
- Optionnel : brancher Grafana sur CloudWatch comme datasource

---

### 20.12 — Auto-scaling

**Objectif** : Adapter automatiquement le nombre de conteneurs à la charge.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- ECS Auto Scaling : politique basée sur le CPU
- Si CPU > 70% → ajouter une tâche (max 3)
- Si CPU < 30% → retirer une tâche (min 1)
- Tester avec un outil de charge (curl en boucle ou k6)

**Analogie intégration** : c'est comme dimensionner un pool de threads automatiquement — adapter la capacité de traitement à la demande.

---

### 20.13 — Test de bout en bout

**Objectif** : Vérifier que tout fonctionne via l'URL publique.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `GET /health` → vérifier la santé
- `POST /restaurants` → créer un restaurant
- `POST /orders` → passer une commande
- `GET /search?q=pizza` → rechercher
- Tout via l'URL publique HTTPS

---

### 20.14 — Destroy

**Objectif** : Supprimer toute l'infrastructure pour ne pas payer.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `terraform destroy` → supprime tout
- Vérifier dans la console AWS : aucune ressource résiduelle
- Vérifier la facturation : 0 €
- Documenter la procédure de recréation (`terraform apply`)

---

## Concepts appris

| Concept | Analogie intégration |
|---|---|
| **Conteneur managé (Fargate)** | Runtime géré — ESB cloud vs on-premise |
| **ALB + Target Groups** | Reverse proxy — routing, health check, TLS |
| **Blue/Green deploy** | Déploiement sans coupure — l'ancien tourne pendant que le nouveau démarre |
| **Auto-scaling** | Adapter la capacité à la charge — pool de threads automatique |
| **Secrets injection** | Pas de secrets dans le code — injection au runtime |
| **Observabilité cloud** | Logs + métriques + alertes |
| **CI/CD complet** | Du commit au déploiement — pipeline de bout en bout |
| **Destroy** | Nettoyage — essentiel pour maîtriser les coûts cloud |

## Prérequis

- Phase 19 terminée (infrastructure Terraform créée)
- Image Docker fonctionnelle (phase 10)
- Pipeline CI/CD existant (phase 16)

## Coût

**~5-15 €/mois** si on dépasse le free tier. Toujours surveiller la console de facturation AWS et **détruire l'infrastructure** quand on ne travaille pas dessus.
