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

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- Installer Terraform CLI, vérifier `terraform --version`
- Installer AWS CLI, vérifier `aws --version`
- Créer un compte AWS Free Tier
- `aws configure` : Access Key, Secret Key, région (`eu-west-3` Paris)
- Créer un utilisateur IAM dédié (pas le root) avec les permissions nécessaires

**Sécurité** : ne jamais utiliser le compte root AWS pour les opérations. Utilisateur IAM dédié avec moindre privilège.

---

### 19.2 — Provider et backend

**Objectif** : Configurer Terraform pour AWS avec un state distant.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `main.tf` : déclarer le provider AWS, la région
- Créer un bucket S3 pour le state Terraform (manuellement, une seule fois)
- Configurer le backend S3 + DynamoDB pour le verrouillage du state
- `terraform init`

**Concept clé** : le state est le fichier où Terraform sait ce qui existe déjà. Sans state distant, impossible de travailler en équipe.

---

### 19.3 — Réseau (VPC)

**Objectif** : Créer un réseau isolé sur AWS.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `network.tf` : VPC avec CIDR `10.0.0.0/16`
- 2 sous-réseaux publics (pour le load balancer) dans 2 AZ
- 2 sous-réseaux privés (pour l'API, la base, le cache) dans 2 AZ
- Internet Gateway + route table pour les sous-réseaux publics
- NAT Gateway pour que les sous-réseaux privés accèdent à internet (pull d'images)
- `terraform plan` → `terraform apply`

**Analogie intégration** : le VPC est comme un réseau privé d'entreprise. Les sous-réseaux publics sont la DMZ (exposée), les privés sont le LAN (protégé).

---

### 19.4 — Security Groups

**Objectif** : Définir les règles de firewall.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `security.tf` : security groups pour chaque composant
- ALB : port 443 (HTTPS) ouvert au public
- API (ECS) : port 8000 uniquement depuis l'ALB
- PostgreSQL (RDS) : port 5432 uniquement depuis l'API
- Redis (ElastiCache) : port 6379 uniquement depuis l'API
- Principe : chaque service n'accepte que le trafic de son appelant direct

**Analogie intégration** : c'est un contrat d'interface réseau — qui peut appeler qui, sur quel port. Comme des ACL dans un ESB.

---

### 19.5 — Base de données (RDS PostgreSQL)

**Objectif** : Créer une instance PostgreSQL managée.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `database.tf` : instance RDS PostgreSQL
- Instance `db.t3.micro` (free tier)
- Sous-réseau privé, security group, backup automatique
- Mot de passe stocké dans AWS Secrets Manager (pas en clair dans le `.tf`)
- `terraform apply`, vérifier la connexion avec `psql`

---

### 19.6 — Cache (ElastiCache Redis)

**Objectif** : Créer un cluster Redis managé.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `cache.tf` : cluster ElastiCache Redis
- Instance `cache.t3.micro` (free tier)
- Sous-réseau privé, security group

---

### 19.7 — Registre d'images (ECR)

**Objectif** : Créer un registre privé pour les images Docker.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `ecr.tf` : repository ECR `resto-api`
- Politique de cycle de vie : garder les 10 dernières images, supprimer les plus anciennes

---

### 19.8 — Variables et outputs

**Objectif** : Paramétrer l'infrastructure et exposer les informations utiles.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `variables.tf` : région, taille d'instance, nom du projet, environnement
- `outputs.tf` : URL de la base RDS, endpoint Redis, URL du repository ECR
- `terraform.tfvars` pour les valeurs (ajouté au `.gitignore`)

---

### 19.9 — Secrets

**Objectif** : Gérer les secrets sans les écrire en clair.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `secrets.tf` : AWS Secrets Manager pour le mot de passe RDS
- Référencer le secret dans la config RDS
- Vérifier que le `.tf` ne contient aucun mot de passe en clair

**Sécurité** : le test qui échoue — vérifier que `terraform plan` ne montre pas le mot de passe en clair dans le diff.

---

### 19.10 — Plan, Apply, Destroy

**Objectif** : Maîtriser le cycle de vie Terraform.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `terraform plan` : voir ce qui va être créé (dry run)
- `terraform apply` : créer l'infrastructure
- Vérifier dans la console AWS que tout existe
- `terraform destroy` : tout supprimer — **essentiel pour le free tier**
- Vérifier dans la console que tout est bien supprimé (pas de frais résiduels)

---

### 19.11 — Modules

**Objectif** : Refactorer en modules réutilisables.

**Statut** : 🔲 À faire

**Ce qu'on fait** :
- `modules/vpc/` : réseau isolé, réutilisable
- `modules/database/` : instance RDS paramétrable
- `modules/cache/` : cluster Redis paramétrable
- Appeler les modules depuis `main.tf` avec des variables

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

## Prérequis

- Compte AWS Free Tier
- Carte bancaire (AWS exige une CB même pour le free tier, mais rien n'est débité si on reste dans les limites)

## Coût

**~0 €** dans le free tier AWS (12 mois). `terraform destroy` supprime tout quand on a fini de tester. Toujours surveiller la console de facturation AWS.
