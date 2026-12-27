# Phase 19 — Infrastructure as Code (Terraform)

## Pourquoi cette phase ?

Jusqu'ici, toute l'infrastructure tourne en local (Docker Compose, Minikube). Pour passer en production cloud, il faut créer des ressources AWS (réseau, base de données, cache, registre d'images). Terraform permet de décrire cette infrastructure en fichiers `.tf` versionnés dans Git — au lieu de cliquer dans la console AWS, on écrit du code.

### Analogie intégration

Au lieu de configurer un ESB à la main (clic par clic dans une console), on a un fichier de configuration versionné et rejouable. Si l'infra est cassée, on la recrée en une commande. C'est l'idempotence appliquée à l'infrastructure : `terraform apply` deux fois donne le même résultat.

## Stack

| Outil | Rôle | Installation |
|---|---|---|
| **Terraform CLI** | Déclaration et provisionnement de l'infrastructure | Binaire Windows |
| **AWS CLI** | Authentification et interaction avec AWS | Installeur Windows |
| **AWS Free Tier** | Compte cloud gratuit 12 mois | Inscription sur aws.amazon.com |

## Flux global

```
Fichiers .tf (Git) ──terraform plan──▶ Dry run ──terraform apply──▶ AWS (infra créée)
                      vérification                  exécution
                                                       │
                                        terraform destroy ──▶ Tout supprimé
                                           nettoyage
```

## Étapes

### 19.1 — Installer Terraform et AWS CLI

**Objectif** : Installer les outils et configurer l'accès AWS.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- Terraform CLI v1.17.3 installé (`C:\tools\terraform\`)
- AWS CLI v2.44.8 installé (MSI)
- Compte AWS Free Tier créé ($100 crédits, 183 jours)
- Utilisateur IAM `terraform-admin` avec `AdministratorAccess`
- `aws configure` : Access Key, Secret Key, région `eu-north-1` (Stockholm), format JSON
- Vérifié avec `aws sts get-caller-identity`

**Sécurité** : ne jamais utiliser le compte root AWS pour les opérations. Utilisateur IAM dédié avec moindre privilège.

**Région** : `eu-north-1` (Stockholm) au lieu de `eu-west-3` (Paris) — restriction du nouveau système de projets AWS.

---

### 19.2 — Provider et backend

**Objectif** : Configurer Terraform pour AWS avec un state distant.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/versions.tf` : version Terraform >= 1.5, provider AWS ~> 5.0
- `infra/main.tf` : provider AWS, région `eu-north-1`
- `terraform init` : plugin AWS v5.100.0 installé
- State local (pas de backend S3 — suffisant pour apprendre)

**Concept clé** : le state est le fichier où Terraform sait ce qui existe déjà. Sans state distant, impossible de travailler en équipe.

---

### 19.3 — Réseau (VPC)

**Objectif** : Créer un réseau isolé sur AWS.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/network.tf` : VPC `10.0.0.0/16`, 2 sous-réseaux publics (10.0.0.0/24, 10.0.1.0/24), 2 privés (10.0.10.0/24, 10.0.11.0/24)
- Internet Gateway + route table pour les sous-réseaux publics
- 2 AZ : `eu-north-1a` et `eu-north-1b`
- `terraform plan` : 9 ressources à créer
- Pas de NAT Gateway (économie — pas nécessaire pour l'apprentissage)

**Analogie intégration** : le VPC est comme un réseau privé d'entreprise. Les sous-réseaux publics sont la DMZ (exposée), les privés sont le LAN (protégé).

---

### 19.4 — Security Groups

**Objectif** : Définir les règles de firewall.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/security.tf` : 4 security groups (ALB, API, DB, Cache)
- ALB : ports 80/443 ouverts au public (ingress `0.0.0.0/0`)
- API : port 8000 uniquement depuis le SG du ALB
- PostgreSQL : port 5432 uniquement depuis le SG de l'API
- Redis : port 6379 uniquement depuis le SG de l'API
- Egress : tout autorisé en sortie (standard)

**Analogie intégration** : c'est un contrat d'interface réseau — qui peut appeler qui, sur quel port. Comme des ACL dans un ESB.

---

### 19.5 — Base de données (RDS PostgreSQL)

**Objectif** : Créer une instance PostgreSQL managée.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/database.tf` : subnet group (privé) + instance RDS PostgreSQL 16.4 `db.t3.micro`
- `infra/variables.tf` : variable `db_password` (sensitive)
- `infra/terraform.tfvars` : valeur du mot de passe (hors Git)
- Utilisateur `resto_app`, base `resto_db`, pas d'accès public
- Security group : seule l'API peut accéder au port 5432

---

### 19.6 — Cache (ElastiCache Redis)

**Objectif** : Créer un cluster Redis managé.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/cache.tf` : subnet group (privé) + cluster ElastiCache Redis `cache.t3.micro`
- 1 nœud, port 6379
- Security group : seule l'API peut accéder au port 6379

---

### 19.7 — Registre d'images (ECR)

**Objectif** : Créer un registre privé pour les images Docker.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/ecr.tf` : repository ECR `resto-api`, tags mutables, force_delete
- Scan de vulnérabilités automatique à chaque push
- Lifecycle policy : garde les 10 dernières images, supprime le reste

---

### 19.8 — Variables et outputs

**Objectif** : Paramétrer l'infrastructure et exposer les informations utiles.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/variables.tf` : variable `db_password` (sensitive)
- `infra/outputs.tf` : vpc_id, rds_endpoint, redis_endpoint, ecr_repository_url
- `infra/terraform.tfvars` : valeur du mot de passe (ajouté au `.gitignore`)

---

### 19.9 — Secrets

**Objectif** : Gérer les secrets sans les écrire en clair.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `infra/secrets.tf` : secret `resto/db-password` dans AWS Secrets Manager
- `recovery_window_in_days = 0` pour suppression immédiate au destroy
- Vérifié : le mot de passe n'apparaît pas en clair dans `terraform plan` (marqué `sensitive`)

**Sécurité** : le test qui échoue — `grep "resto_dev_2026"` sur `terraform plan` ne trouve rien ✅

---

### 19.10 — Plan, Apply, Destroy

**Objectif** : Maîtriser le cycle de vie Terraform.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `terraform plan` : 19 → 21 ressources (après ajout secrets)
- `terraform apply` : 21 ressources créées sur AWS (eu-north-1)
- Vérifié dans la console AWS : VPC, RDS, ElastiCache, ECR tous visibles
- Fix : PostgreSQL 16.4 → 16.16 (version 16.4 indisponible dans eu-north-1)
- `terraform destroy` : 21 ressources supprimées, state vide, 0 coût résiduel

---

### 19.11 — Modules

**Objectif** : Refactorer en modules réutilisables.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- `modules/vpc/` : réseau (VPC, subnets, IGW, route table) paramétrable
- `modules/database/` : RDS PostgreSQL paramétrable
- `modules/cache/` : ElastiCache Redis paramétrable
- `main.tf` réécrit pour appeler les modules avec câblage des paramètres
- `terraform state mv` pour migrer les ressources existantes sans les recréer
- `terraform plan` → "No changes" (migration parfaite)

**Analogie intégration** : les modules sont comme des sous-flux packagés dans un ESB — composants réutilisables avec des paramètres d'entrée et des sorties.

---

## Concepts appris

| Concept | Analogie intégration |
|---|---|
| **Infra as Code** | Config de flux versionné — scriptable vs clic-clic |
| **Plan / Apply** | Dry run avant exécution — mode simulation |
| **State** | État de référence — Terraform sait ce qui existe déjà |
| **Idempotence** | `apply` 2 fois = même résultat |
| **Modules** | Composants réutilisables — sous-flux packagés |
| **Moindre privilège** | Security groups = qui peut parler à qui |
| **Destroy** | Nettoyage complet — essentiel pour le free tier |
| **Secrets** | Jamais en clair dans le code — Secrets Manager |

## Fichiers créés

| Fichier | Rôle |
|---|---|
| `infra/versions.tf` | Versions Terraform et provider AWS |
| `infra/main.tf` | Provider + appel des 3 modules |
| `infra/variables.tf` | Variable `db_password` (sensitive) |
| `infra/terraform.tfvars` | Valeur du mot de passe (hors Git) |
| `infra/security.tf` | 4 security groups (ALB, API, DB, Cache) |
| `infra/ecr.tf` | Repository ECR + lifecycle policy |
| `infra/secrets.tf` | AWS Secrets Manager |
| `infra/outputs.tf` | Endpoints (RDS, Redis, ECR, VPC) |
| `infra/modules/vpc/main.tf` | VPC, subnets, IGW, route table |
| `infra/modules/vpc/variables.tf` | Paramètres : project_name, vpc_cidr |
| `infra/modules/vpc/outputs.tf` | vpc_id, subnet IDs |
| `infra/modules/database/main.tf` | RDS PostgreSQL, subnet group |
| `infra/modules/database/variables.tf` | Paramètres : project_name, subnet_ids, sg, password |
| `infra/modules/database/outputs.tf` | endpoint RDS |
| `infra/modules/cache/main.tf` | ElastiCache Redis, subnet group |
| `infra/modules/cache/variables.tf` | Paramètres : project_name, subnet_ids, sg |
| `infra/modules/cache/outputs.tf` | endpoint Redis |

## Prérequis

- Compte AWS Free Tier
- Carte bancaire (AWS exige une CB même pour le free tier, mais rien n'est débité si on reste dans les limites)

## Coût

**~0 €** dans le free tier AWS (12 mois). `terraform destroy` supprime tout quand on a fini de tester. Toujours surveiller la console de facturation AWS.
