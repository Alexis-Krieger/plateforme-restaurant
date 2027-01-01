# Notes consolidation — Infrastructure

Dockerfile, CI/CD, compose.yaml, Nginx, Terraform (ECS, ALB, VPC, modules, monitoring, autoscaling).

---

## compose.yaml — Orchestration locale (Docker Compose)

### Vue d'ensemble des services

```
Services Infrastructure (13) :
  postgres, redis, rabbitmq, kafka, opensearch,
  mailhog, s3mock, prometheus, grafana,
  clickhouse, keycloak, openbao, openbao-init

Services Application (6) :
  api, worker, notification-worker, analytics-worker,
  scheduler, frontend

Service Réseau (1) :
  reverse-proxy (Nginx)
```

### Points clés

- **postgres** : healthcheck `pg_isready`, volume `pgdata`, mot de passe via `$POSTGRES_PASSWORD` (env var)
- **kafka** : mode KRaft (pas de Zookeeper), `KAFKA_PROCESS_ROLES: broker,controller` — un seul noeud fait les deux
- **opensearch** : `DISABLE_SECURITY_PLUGIN: "true"` — pas d'auth en dev
- **s3mock** : Adobe S3Mock au lieu de MinIO, `initialBuckets: resto-images` crée le bucket au démarrage
- **openbao-init** : conteneur éphémère (`restart: "no"`) qui peuple OpenBao avec les secrets, puis s'arrête

### L'API et ses env vars

```yaml
api:
  environment:
    ROOT_PATH: /api
    DATABASE_URL: postgresql+psycopg://placeholder:placeholder@postgres:5432/resto_db
    BAO_ADDR: http://openbao:8200
    BAO_TOKEN: dev-root-token
```

- `DATABASE_URL` contient `placeholder:placeholder` — config.py remplace le mot de passe via OpenBao
- Chaque service ne reçoit que les env vars dont il a besoin (moindre privilège)
- `depends_on` avec `condition: service_healthy` pour PostgreSQL — attend que `pg_isready` réponde avant de démarrer l'API

### Workers = même image, commande différente

```yaml
worker:
  build: ./backend
  command: ["uv", "run", "python", "-m", "resto_api.worker"]
```

- Tous les workers utilisent la même image Docker que l'API
- Seul le `command` change — chaque worker lance son module Python

### Analogie intégration

Fichier d'orchestration déclaratif — décrit tous les composants du SI et leurs connexions. Équivalent d'un plan de déploiement ESB : quels flux, quels connecteurs, quelles dépendances.

---

## nginx/reverse-proxy.conf — Reverse proxy + sécurité

### Rate limiting

```nginx
limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;
```

- 10 requêtes/seconde par IP, burst de 20 (files d'attente de 20 requêtes supplémentaires)
- Au-delà → 429 Too Many Requests
- Protection contre le brute force et le DDoS basique

### Redirection HTTP → HTTPS

```nginx
server {
    listen 80;
    return 301 https://$host$request_uri;
}
```

- Toute requête HTTP est redirigée en HTTPS (301 permanent)

### Security Headers

| Header | Rôle |
|--------|------|
| Strict-Transport-Security | Force HTTPS pendant 1 an (HSTS) |
| X-Content-Type-Options: nosniff | Empêche le navigateur de deviner le type MIME |
| X-Frame-Options: DENY | Empêche l'intégration en iframe (anti-clickjacking) |
| Referrer-Policy | Limite les infos envoyées dans le header Referer |
| Permissions-Policy | Désactive caméra, micro, géolocalisation |

### Aiguillage des routes

```
/api/*   -> http://api:8000/       (proxy_pass retire /api/)
/auth/*  -> http://keycloak:8080   (garde /auth/)
/*       -> http://frontend:80     (catch-all)
  +-- *.js, *.css, *.png -> Cache 1 an (immutable)
```

- `proxy_set_header X-Real-IP` → transmet l'IP du client à FastAPI (pour les logs)
- `proxy_set_header X-Forwarded-Proto` → dit à FastAPI que la requête originale était en HTTPS
- Cache des fichiers statiques (JS, CSS, images) : 1 an, `immutable` — les fichiers Vite ont un hash dans le nom, jamais le même fichier deux fois

### Analogie intégration

Point d'entrée unique du SI — comme un API Gateway ou un ESB frontal qui route, sécurise et limite le trafic avant de le distribuer aux services internes.

---

## Dockerfile.prod — Empaqueter l'API en conteneur

### Multi-stage build : deux étapes

```
Stage 1 (builder)                    Stage 2 (finale)
+-------------------------------+    +-------------------------------+
| python:3.11-slim              |    | python:3.11-slim              |
| + uv (outil de build)        |    | + code + dependances          |
| + dependances                 | -> | + user non-root "resto"       |
| + code source                 |    | + healthcheck                 |
| + fichiers temporaires        |    |                               |
|                               |    | PAS de uv                    |
| ~500 Mo                       |    | PAS de fichiers de build      |
+-------------------------------+    | ~200 Mo                       |
  jetee apres le build               +-------------------------------+
```

### Stage 1 — builder (installer les dépendances)

```dockerfile
FROM python:3.11-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
```

- Image Python légère (`slim` ~150 Mo vs ~900 Mo full)
- Copie `uv` depuis l'image officielle (multi-stage import)

```dockerfile
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src/ src/
RUN uv sync --frozen --no-dev
```

- **En deux temps** pour le cache Docker : si le code change mais pas les dépendances, la première couche est réutilisée
- `--frozen` → lockfile exact (reproductible)
- `--no-dev` → pas pytest, etc.

### Stage 2 — image finale (légère et sécurisée)

```dockerfile
FROM python:3.11-slim
RUN groupadd -r resto && useradd -r -g resto resto
COPY --from=builder /app /app
USER resto
```

- Nouvelle image propre (uv pas copié, fichiers de build pas copiés)
- Utilisateur **non-root** `resto` → si l'app est compromise, pas de droits root
- `COPY --from=builder` → copie seulement le résultat du stage 1

### Healthcheck

```dockerfile
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3
    CMD python -c "urllib.request.urlopen('http://localhost:8000/health')"
```

- Docker vérifie toutes les 30s que l'app répond sur `/health`
- 3 échecs → conteneur marqué `unhealthy`
- `start-period=10s` → laisse le temps à l'app de démarrer

### Analogie intégration

Packager un livrable d'intégration : compiler dans un environnement de build, copier uniquement le résultat en production. Pas d'outils de dev en prod, pas de droits inutiles — principe du moindre privilège.

---

## ci.yml — Pipeline CI/CD (GitHub Actions)

### Déclencheur

- Push sur `master` ou PR vers `master` → le pipeline se lance
- Une PR lance les tests mais **pas** le deploy

### Job 1 : test — vérifier le code

```
Services demandes par le job :
  +-- PostgreSQL (resto_db_test)   port 5432
  +-- Redis                         port 6379

Steps :
  1. checkout        -> recupere le code
  2. setup-uv        -> installe uv
  3. uv sync         -> installe les dependances
  4. ruff check      -> lint (style + erreurs)
  5. pip-audit       -> vulnerabilites dans les dependances
  6. pytest          -> tests unitaires + integration
```

- GitHub Actions démarre de vrais conteneurs PostgreSQL/Redis (comme un mini Docker Compose)
- 3 niveaux de vérification : style (ruff) → sécurité (pip-audit) → fonctionnel (pytest)

### Job 2 : build — construire l'image Docker

- `needs: test` → s'exécute seulement si les tests passent
- Construit l'image et la push sur **GHCR** (GitHub Container Registry)
- 2 tags : `latest` + SHA du commit (pour revenir en arrière)

### Job 3 : deploy — déployer sur AWS

- `needs: test` + `if: master && push` → seulement sur un push sur master, pas sur une PR
- Build avec `Dockerfile.prod` (multi-stage, non-root)
- Push vers **ECR** (AWS Container Registry)
- `aws ecs update-service --force-new-deployment` → ECS télécharge la nouvelle image

### Flux complet

```
git push master
  |
  v
Job "test"
  +-- ruff (lint) + pip-audit (securite) + pytest (tests)
  |
  +-- ECHEC -> stop
  +-- SUCCES v
              |
  +-----------+-----------+
  |                       |
  v                       v
Job "build"           Job "deploy"
(push GHCR)           (seulement master)
                          |
                          v
                      push ECR + ecs update-service
                      -> ECS deploie la nouvelle image
```

### Analogie intégration

Pipeline d'intégration continue — chaque étape valide le livrable avant de le promouvoir. Si une échoue, on bloque la suite. Le deploy vers la prod n'est possible que depuis la branche principale.

---

## ecs.tf — Déploiement AWS (Infrastructure as Code)

### 4 ressources Terraform

**1. CloudWatch Log Group** — où vont les logs
- Les logs du middleware `log_requests` arrivent ici
- `retention_in_days = 7` → supprimés après 7 jours

**2. ECS Cluster** — regroupement logique de services

**3. ECS Task Definition** — la recette du conteneur

```
task_definition :
  +-- FARGATE (serverless, AWS gere les serveurs)
  +-- cpu: 256 (0.25 vCPU), memory: 512 Mo
  +-- image : depuis ECR (poussee par le CI)
  +-- portMappings : expose port 8000
  +-- environment :
  |     DATABASE_URL -> endpoint RDS (module.database.endpoint)
  |     REDIS_URL    -> endpoint ElastiCache (module.cache.endpoint)
  +-- logConfiguration -> CloudWatch
  +-- healthCheck -> /health (meme que le Dockerfile)
```

- Les env vars sont construites avec les endpoints des autres modules Terraform
- config.py les lit → même app en AWS sans changer le code

**4. ECS Service** — comment faire tourner le conteneur

- `desired_count = 1` → un conteneur (l'autoscaling peut en ajouter)
- `subnets` → dans quels sous-réseaux
- `security_groups` → les règles firewall (security.tf)
- `load_balancer` → l'ALB distribue le trafic vers le(s) conteneur(s)

### Schéma global AWS

```
Internet
  |
  v
ALB (load balancer) -- port 443 (HTTPS)
  |
  v
ECS Service (Fargate)
  +-- Task 1 (conteneur resto-api) -- port 8000
  |     +-- env: DATABASE_URL -> RDS
  |     +-- env: REDIS_URL -> ElastiCache
  |     +-- logs -> CloudWatch
  |
  +-- Task 2 (si autoscaling) -- port 8000
```

Equivalent cloud de Docker Compose + Nginx, mais managé par AWS.

### Analogie intégration

Déploiement déclaratif — tu décris **ce que tu veux** (1 conteneur, 256 CPU, connecté à telle base), pas comment le faire. Terraform traduit en appels API AWS. Même principe qu'un flux déclaratif dans un ESB.

---

## security.tf — Règles firewall AWS (Security Groups)

### Le principe

En cloud, tout est ouvert par défaut. Les Security Groups = firewalls virtuels autour de chaque composant, pour dire **qui peut parler à qui**.

### 4 Security Groups chaînés en cascade

```
Internet
  |
  | port 443 + 80 (HTTPS/HTTP)
  v
+------------------+
| SG: resto-alb    |  <- accepte tout le monde (0.0.0.0/0)
| (load balancer)  |
+------------------+
  |
  | port 8000 (seulement depuis SG alb)
  v
+------------------+
| SG: resto-api    |  <- accepte UNIQUEMENT le trafic du SG alb
| (conteneur ECS)  |
+------------------+
  |                 |
  | port 5432       | port 6379
  v                 v
+-----------+  +-----------+
| SG: db    |  | SG: cache |  <- acceptent UNIQUEMENT le trafic du SG api
| (RDS)     |  | (Redis)   |
+-----------+  +-----------+
```

### La clé : référencer un SG, pas une IP

```hcl
# SG de l'API : port 8000, seulement depuis le SG de l'ALB
ingress {
    from_port       = 8000
    security_groups = [aws_security_group.alb.id]   # pas une IP !
}
# SG de la DB : port 5432, seulement depuis le SG de l'API
ingress {
    from_port       = 5432
    security_groups = [aws_security_group.api.id]   # pas une IP !
}
```

- Seul l'ALB peut parler à l'API (pas Internet directement)
- Seule l'API peut parler à PostgreSQL et Redis
- Même en connaissant l'IP de la DB → bloqué

### Ingress vs Egress

- **ingress** = trafic entrant (qui peut me parler ?) → restrictif
- **egress** = trafic sortant (à qui je peux parler ?) → ouvert (`0.0.0.0/0`)
- `0.0.0.0/0` en ingress = seulement sur l'ALB (point d'entrée public)

### Analogie intégration

Principe du **moindre privilège** appliqué au réseau. Dans un ESB, on ne donne pas accès à la base à tous les flux — seulement ceux qui en ont besoin. Chaque maillon ne voit que ses voisins directs.

---

## main.tf — Assemblage des modules Terraform

Point d'entrée Terraform. Déclare le provider AWS (eu-north-1) et assemble les 3 modules :

```hcl
module "vpc"      → ./modules/vpc       (réseau)
module "database" → ./modules/database   (RDS PostgreSQL)
module "cache"    → ./modules/cache      (ElastiCache Redis)
```

- Chaque module reçoit les outputs des autres : `subnet_ids = module.vpc.private_subnet_ids`
- `security_group_id` vient de security.tf — le chaînage des SG

### variables.tf / outputs.tf

- **variables** : `db_password` (sensitive, jamais dans les logs) et `alert_email`
- **outputs** : expose les endpoints (RDS, Redis, ECR, ALB) pour le CI/CD et le debug

### versions.tf

- `required_version >= 1.5` et provider AWS `~> 5.0`
- Verrouille les versions pour la reproductibilité

---

## modules/vpc — Réseau AWS

Crée l'isolation réseau :

```
VPC (10.0.0.0/16)
  +-- 2 subnets publics  (ALB, Internet Gateway)
  |     +-- map_public_ip_on_launch = true
  |     +-- route 0.0.0.0/0 -> Internet Gateway
  |
  +-- 2 subnets privés   (RDS, ElastiCache, ECS)
        +-- pas d'IP publique
        +-- pas de route vers Internet
```

- **2 AZ** (Availability Zones) pour la haute disponibilité — si une AZ tombe, l'autre prend le relais
- `cidrsubnet(var.vpc_cidr, 8, count.index)` — découpe le /16 en sous-réseaux /24 automatiquement
- Subnets publics = Internet accessible. Subnets privés = isolés, accessibles seulement via les SG

### Analogie intégration

Segmentation réseau — comme les zones DMZ / LAN dans une architecture classique. Les services publics (ALB) en DMZ, les données (DB, cache) en réseau interne.

---

## modules/database — RDS PostgreSQL

```
aws_db_instance "postgres" :
  engine         : postgres 16.16
  instance_class : db.t3.micro (plus petit, ~15$/mois)
  storage        : 20 Go gp3
  db_name        : resto_db
  username       : resto_app
  password       : var.db_password (depuis terraform.tfvars, jamais committé)
  publicly_accessible : false (subnet privé uniquement)
  skip_final_snapshot : true (dev — en prod on le met à false)
```

- `db_subnet_group` place l'instance dans les subnets privés
- `vpc_security_group_ids` attache le SG database (seule l'API peut y accéder)

---

## modules/cache — ElastiCache Redis

```
aws_elasticache_cluster "redis" :
  engine    : redis
  node_type : cache.t3.micro (plus petit, ~12$/mois)
  nodes     : 1
  port      : 6379
```

- Même logique : subnet privé + SG cache (seule l'API y accède)
- En prod : `num_cache_nodes > 1` pour la réplication

---

## ecr.tf — Container Registry AWS

```
aws_ecr_repository "api" :
  scan_on_push = true   -> scanne les vulnérabilités à chaque push d'image

aws_ecr_lifecycle_policy :
  Garder les 10 dernières images, supprimer les anciennes
```

- Le CI (`ci.yml`) push l'image ici, ECS la télécharge
- `scan_on_push` = sécurité automatique (CVE dans les dépendances)

---

## secrets.tf — AWS Secrets Manager

```
aws_secretsmanager_secret "db_password" :
  name = "resto/db-password"
  recovery_window_in_days = 0  (suppression immédiate, dev uniquement)
```

- Stocke le mot de passe DB dans AWS (pas dans le code, pas dans les env vars en clair)
- En dev : `terraform.tfvars` fournit la valeur, exclu du git via `.gitignore`
- Équivalent AWS d'OpenBao (qui gère les secrets en local)

---

## iam.tf — Rôle IAM pour ECS

```
aws_iam_role "ecs_execution" :
  assume_role_policy -> ecs-tasks.amazonaws.com peut assumer ce rôle

aws_iam_role_policy_attachment :
  AmazonECSTaskExecutionRolePolicy (pull ECR, écrire CloudWatch)
```

- ECS a besoin de permissions pour télécharger l'image Docker depuis ECR et envoyer les logs à CloudWatch
- Le rôle est attaché à la task_definition dans ecs.tf

---

## alb.tf — Load Balancer

```
aws_lb "main" :
  type     : application (HTTP/HTTPS, pas TCP)
  internal : false (public)
  subnets  : publics (accessible depuis Internet)
  SG       : resto-alb (ports 80/443 ouverts)

aws_lb_target_group "api" :
  port        : 8000
  target_type : ip (Fargate = IP dynamique, pas d'instance EC2)
  health_check : GET /health, 2 succès = healthy, 3 échecs = unhealthy

aws_lb_listener "http" :
  port 80 -> forward vers le target group
```

- L'ALB fait le même rôle que Nginx en production : point d'entrée, health check, distribution du trafic
- `target_type = "ip"` — Fargate n'a pas d'instances EC2, les conteneurs ont des IP dans le VPC

---

## monitoring.tf — Alertes et dashboard CloudWatch

### Alertes SNS

- **SNS topic** `resto-alerts` + abonnement email → notifications par email
- **Alarme CPU** : si CPU ECS > 80% pendant 10 min → email
- **Alarme 5xx** : si plus de 10 erreurs 5xx en 5 min → email
- `treat_missing_data = "notBreaching"` → pas d'alerte si pas de trafic (sinon faux positifs la nuit)

### Dashboard CloudWatch

4 widgets : CPU ECS, Mémoire ECS, Nombre de requêtes ALB, Erreurs 5xx ALB.

### Analogie intégration

Monitoring de flux — comme les alertes dans un ordonnanceur (Control-M, Talend) qui préviennent quand un flux dépasse un seuil de temps ou d'erreurs.

---

## autoscaling.tf — Mise à l'échelle automatique

```
aws_appautoscaling_target :
  min_capacity = 1
  max_capacity = 3

aws_appautoscaling_policy "scale_out" :
  target_value = 70  (CPU moyen)
  scale_out_cooldown = 60s   (attend 1 min après un scale-out)
  scale_in_cooldown  = 300s  (attend 5 min avant de retirer un conteneur)
```

- Si CPU moyen > 70% → ajoute un conteneur (jusqu'à 3)
- Si CPU redescend → retire un conteneur (jusqu'à 1, après 5 min de cooldown)
- Le cooldown évite les oscillations (ajouter/retirer en boucle)

### Analogie intégration

Comme un pool de workers dynamique dans un ESB : quand la charge monte, on ajoute des instances de traitement. Quand elle redescend, on les libère.
