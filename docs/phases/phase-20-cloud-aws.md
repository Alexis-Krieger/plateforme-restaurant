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

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Multi-stage build : étape build (dépendances) + étape runtime (image slim)
- User non-root dans le conteneur (`resto`, pas `root`)
- Health check intégré (`/health` via urllib)
- Image : 397 Mo (raisonnable vu les nombreuses dépendances)

---

### 20.2 — Push sur ECR

**Objectif** : Publier l'image sur le registre privé AWS.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `aws ecr get-login-password` pour s'authentifier
- `docker tag` + `docker push` vers le repository ECR (créé en phase 19)
- Image `resto-api:latest` visible dans la console ECR

---

### 20.3 — Task Definition ECS

**Objectif** : Déclarer le conteneur dans ECS.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Terraform : `ecs.tf` (cluster, task definition, log group) + `iam.tf` (rôle ECS execution)
- Fargate, 0.25 vCPU, 512 Mo RAM, port 8000
- Health check : `/health` sur le port 8000
- Log driver : `awslogs` → CloudWatch (`/ecs/resto-api`, rétention 7 jours)

**Analogie intégration** : la task definition est le contrat de déploiement — comme une fiche de configuration de service dans un ESB.

---

### 20.4 — Service ECS Fargate

**Objectif** : Lancer le conteneur sur Fargate.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Terraform : ECS service Fargate dans `ecs.tf`
- 1 tâche, subnet privé, security group API, pas d'IP publique
- Le conteneur tourne mais n'est pas encore accessible (pas d'ALB)

---

### 20.5 — Load Balancer (ALB)

**Objectif** : Exposer l'API derrière un load balancer.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Terraform : `alb.tf` (ALB, target group, listener HTTP port 80)
- ALB dans les subnets publics, target group IP vers ECS port 8000
- Health check ALB sur `/health`
- API accessible sur `http://resto-alb-136530403.eu-north-1.elb.amazonaws.com`

**Analogie intégration** : l'ALB est l'équivalent cloud du reverse proxy Nginx de la phase 12 — point d'entrée unique, distribution du trafic.

**Problèmes rencontrés** :
- Conteneur en subnet privé → pas d'accès ECR → déplacé en subnet public avec IP publique
- `uv` non trouvé dans le stage final → ajouté `COPY --from` puis remplacé par appel Python direct
- Cache `uv` permission denied → créé `/home/resto/.cache`
- `uv run` re-sync au runtime → contourné avec `CMD [python -c "from resto_api import main; main()"]`
- `DATABASE_URL` sans credentials → ajouté `resto_app:password@endpoint`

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

**Statut** : ⏭️ Documenté (non implémenté)

**Concept** : en prod, le mot de passe DB serait injecté via `secrets` (Secrets Manager → task definition) au lieu de `environment`. Le conteneur reçoit le secret au démarrage sans qu'il apparaisse dans la config ECS. Nécessite de modifier le code pour accepter DATABASE_PASSWORD séparément au lieu de DATABASE_URL complet.

**Ce qu'il faudrait** :
- Policy IAM `secretsmanager:GetSecretValue` sur le rôle ECS execution
- Bloc `secrets` dans la container definition (au lieu de `environment` pour le mot de passe)
- Modifier `config.py` pour assembler DATABASE_URL à partir de variables séparées

---

### 20.9 — Pipeline CI/CD complet

**Objectif** : Déployer automatiquement à chaque push sur main.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Job `deploy` ajouté dans `ci.yml` : configure AWS → login ECR → build Dockerfile.prod → push ECR → force-new-deployment ECS
- Secrets GitHub : `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`
- Deploy uniquement sur push master (pas les PRs)
- Jobs `build` (GHCR) et `deploy` (ECR+ECS) en parallèle après `test`

---

### 20.10 — Logs (CloudWatch)

**Objectif** : Centraliser les logs du conteneur.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Log group `/ecs/resto-api` créé dans `ecs.tf`, rétention 7 jours
- Driver `awslogs` dans la task definition → logs JSON envoyés automatiquement
- Utilisé pour débugger les erreurs de déploiement (uv, permissions, DATABASE_URL)

---

### 20.11 — Monitoring et alertes

**Objectif** : Surveiller la santé de l'API en production.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Terraform : `monitoring.tf` (SNS topic, alarmes, dashboard)
- Dashboard CloudWatch `resto-api` : 4 widgets (CPU, mémoire, requêtes ALB, erreurs 5xx)
- Alarme CPU > 80% pendant 10 min → notification e-mail via SNS
- Alarme 5xx > 10 en 5 min → notification e-mail via SNS
- Subscription e-mail confirmée

---

### 20.12 — Auto-scaling

**Objectif** : Adapter automatiquement le nombre de conteneurs à la charge.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Terraform : `autoscaling.tf` (target + policy Target Tracking)
- Cible : CPU moyen à 70%, min 1 tâche, max 3 tâches
- Scale out cooldown 60s, scale in cooldown 300s
- AWS gère automatiquement l'ajout/retrait de conteneurs

**Analogie intégration** : c'est comme dimensionner un pool de threads automatiquement — adapter la capacité de traitement à la demande.

---

### 20.13 — Test de bout en bout

**Objectif** : Vérifier que tout fonctionne via l'URL publique.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `GET /health` → `{"status":"ok","checks":{"postgres":"ok","redis":"ok"}}` ✅
- `HEAD /docs` → HTTP 200, Swagger accessible ✅
- `GET /restaurants` → 500 (tables pas migrées sur RDS — normal, connexion DB fonctionne)
- Pipeline complet vérifié : ALB → ECS Fargate → conteneur → RDS + ElastiCache

---

### 20.14 — Destroy

**Objectif** : Supprimer toute l'infrastructure pour ne pas payer.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `terraform destroy` → toutes les ressources supprimées
- Procédure de recréation : `terraform apply` (tout est dans le code)
- Toujours vérifier la console AWS Billing après un destroy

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
