# Cheatsheet — Commandes essentielles

Référence rapide des commandes utilisées dans le projet. Pattern commun : `outil action --paramètres` — et `--help` pour découvrir.

## AWS CLI

| Commande | Rôle |
|---|---|
| `aws configure` | Configurer les credentials (access key, region) |
| `aws sts get-caller-identity` | Vérifier qui tu es (compte, user) |
| `aws ce get-cost-and-usage --time-period ...` | Consulter la facturation |
| **ECS** | |
| `aws ecs list-clusters` | Lister les clusters |
| `aws ecs list-services --cluster <nom>` | Lister les services d'un cluster |
| `aws ecs describe-services --cluster <nom> --services <srv>` | État d'un service (running, pending, events) |
| `aws ecs describe-tasks --cluster <nom> --tasks <arn>` | Détail d'une tâche (IP, status, santé) |
| `aws ecs run-task --cluster <nom> --task-definition <td>` | Lancer une tâche ponctuelle (migration, script) |
| `aws ecs update-service --cluster <nom> --service <srv> --force-new-deployment` | Forcer un redéploiement |
| **ECR** | |
| `aws ecr get-login-password \| docker login ...` | S'authentifier au registre Docker |
| `aws ecr describe-images --repository-name <repo>` | Lister les images poussées |
| **RDS** | |
| `aws rds describe-db-instances` | Lister les bases de données |
| **CloudWatch** | |
| `aws logs describe-log-groups` | Lister les log groups |
| `aws logs tail /ecs/resto-api --follow` | Suivre les logs en temps réel |
| `aws cloudwatch describe-alarms` | État des alarmes |
| **S3** | |
| `aws s3 ls` | Lister les buckets |
| `aws s3 cp <fichier> s3://<bucket>/` | Uploader un fichier |

## Terraform

| Commande | Rôle |
|---|---|
| `terraform init` | Télécharger les providers (1ère fois ou après modif) |
| `terraform plan` | Prévisualiser les changements (sans rien modifier) |
| `terraform apply` | Appliquer les changements (crée/modifie les ressources) |
| `terraform destroy` | Supprimer toutes les ressources |
| `terraform output` | Afficher les valeurs de sortie (endpoints, DNS…) |
| `terraform state list` | Lister les ressources gérées par Terraform |
| `terraform state show <ressource>` | Détail d'une ressource dans le state |
| `terraform fmt` | Formater les fichiers .tf (indentation) |
| `terraform validate` | Vérifier la syntaxe sans rien exécuter |

## Docker

| Commande | Rôle |
|---|---|
| `docker build -f Dockerfile.prod -t <tag> .` | Construire une image |
| `docker run --rm <image> <cmd>` | Lancer un conteneur (supprimé après exécution) |
| `docker ps` | Conteneurs en cours |
| `docker logs <conteneur>` | Logs d'un conteneur |
| `docker images` | Lister les images locales |
| `docker tag <image> <registre>/<repo>:<tag>` | Taguer pour un registre distant |
| `docker push <registre>/<repo>:<tag>` | Pousser vers un registre |
| `docker compose up -d` | Démarrer tous les services |
| `docker compose down` | Arrêter et supprimer les conteneurs |
| `docker compose logs -f <service>` | Suivre les logs d'un service |
| `docker system prune -a` | Nettoyer images/conteneurs inutilisés |

## Kubernetes (kubectl)

| Commande | Rôle |
|---|---|
| `kubectl get pods` | Lister les pods |
| `kubectl get svc` | Lister les services (ports exposés) |
| `kubectl describe pod <nom>` | Détail d'un pod (events, erreurs) |
| `kubectl logs <pod>` | Logs d'un pod |
| `kubectl apply -f <fichier.yaml>` | Appliquer un manifeste |
| `kubectl delete -f <fichier.yaml>` | Supprimer une ressource |
| `kubectl scale deployment <nom> --replicas=3` | Changer le nombre de réplicas |
| `kubectl exec -it <pod> -- /bin/sh` | Ouvrir un shell dans un pod |
| `kubectl port-forward svc/<nom> 8080:80` | Tunnel local vers un service |

## Git

| Commande | Rôle |
|---|---|
| `git status` | État du working tree |
| `git diff` | Voir les modifications |
| `git add <fichiers>` | Stager des fichiers |
| `git commit -m "message"` | Committer |
| `git push` | Pousser sur le remote |
| `git log --oneline -10` | 10 derniers commits |
| `git stash -u` | Mettre de côté les modifs (y compris untracked) |
| `git stash pop` | Récupérer les modifs mises de côté |
| `git branch -a` | Lister toutes les branches |
| `git checkout -b <branche>` | Créer et basculer sur une branche |

## Python (uv / backend)

| Commande | Rôle |
|---|---|
| `uv sync` | Installer les dépendances |
| `uv add <package>` | Ajouter une dépendance |
| `uv run pytest tests/ -v` | Lancer les tests |
| `uv run ruff check src/` | Lint du code |
| `uv run pip-audit` | Audit sécurité des dépendances |
| `uv run alembic upgrade head` | Appliquer toutes les migrations |
| `uv run alembic revision --autogenerate -m "desc"` | Créer une migration |
| `uv run alembic downgrade -1` | Annuler la dernière migration |

## GitHub CLI (gh)

| Commande | Rôle |
|---|---|
| `gh repo view` | Infos du dépôt |
| `gh pr create --title "..." --body "..."` | Créer une pull request |
| `gh pr list` | Lister les PRs ouvertes |
| `gh run list` | Lister les exécutions CI/CD |
| `gh run view <id>` | Détail d'une exécution |
| `gh secret set <NOM>` | Ajouter un secret au repo |
