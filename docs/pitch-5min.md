# Pitch — Plateforme Restaurant (5 min)

## 1. Accroche (30s)

> J'ai construit une plateforme de commande de restaurants distribuée, de zéro, en 20 étapes. Pas un tuto copié-collé — un vrai système avec 15 composants qui communiquent entre eux : API, frontend, auth, cache, messagerie, recherche, pipeline data, le tout déployé sur AWS avec du CI/CD automatisé. L'objectif : apprendre le DevSecOps par la pratique, en partant de mon expérience en intégration.

## 2. D'où je viens (30s)

> Je suis développeur d'intégration depuis 7 ans — flux de données entre systèmes, ETL, contrats d'interface, rejeu, idempotence. Je connais bien les problèmes de fiabilité des échanges inter-systèmes. J'ai voulu transposer ces compétences vers le DevSecOps, et pour ça il me fallait un projet concret, pas juste de la théorie.

## 3. Ce que j'ai construit (1min30)

> La plateforme a 3 couches :
>
> **L'applicatif** — une API REST en Python/FastAPI, un frontend React/TypeScript, une auth OAuth2 avec Keycloak. Les restaurants publient leur menu, les clients commandent.
>
> **L'infrastructure** — Redis pour le cache avec retry et circuit breaker, RabbitMQ pour les tâches asynchrones, Kafka pour les événements temps réel, OpenSearch pour la recherche full-text. Tout conteneurisé avec Docker Compose, testé sur Kubernetes avec minikube.
>
> **Le pipeline data** — extraction incrémentale depuis PostgreSQL avec dlt, transformation SQL avec dbt, stockage colonne dans ClickHouse, orchestré par Airflow. Dashboard Grafana avec alertes métier.
>
> Le tout déployé sur AWS : ECS Fargate derrière un load balancer, avec auto-scaling, monitoring CloudWatch, et un pipeline CI/CD GitHub Actions qui déploie automatiquement à chaque push.

## 4. Les choix techniques intéressants (1min)

> Quelques décisions que je peux défendre :
>
> **Dégradation gracieuse** — le cache Redis est protégé par un circuit breaker. Si Redis tombe, l'API continue à fonctionner sans cache, au lieu de crasher. C'est un réflexe d'intégrateur : un composant en panne ne doit pas bloquer tout le flux.
>
> **Sécurité dès le début** — utilisateur dédié en base (moindre privilège), user non-root dans les conteneurs Docker, secrets injectés par OpenBao, audit CVE automatique dans le pipeline CI. J'ai appliqué le principe : un contrôle de sécurité ne vaut que si on l'a vu échouer.
>
> **Infrastructure as Code** — toute l'infra AWS est dans Terraform, découpée en modules réutilisables. Je peux recréer tout l'environnement en une commande, et le détruire pour ne pas payer.

## 5. Ce que j'ai appris (1min)

> Ce projet m'a fait passer de "je sais configurer un flux" à "je sais construire et opérer un système distribué".
>
> Concrètement, j'ai appris que le cloud, c'est 20% de technique et 80% de mise en réseau — un conteneur en subnet privé qui ne peut pas atteindre ECR, un security group qui bloque le trafic, un NAT Gateway à 30$/mois juste pour sortir sur internet.
>
> J'ai aussi compris que le monitoring, ce n'est pas un luxe — c'est grâce aux logs CloudWatch que j'ai débugué 4 problèmes de déploiement en production.
>
> Et surtout : la résilience se teste, elle ne se décrète pas. J'ai arrêté Redis en plein fonctionnement pour vérifier que le circuit breaker marchait vraiment.

## 6. Conclusion (30s)

> Le code est public sur GitHub, avec la documentation de chaque phase — les objectifs, les erreurs que j'ai faites, et comment je les ai corrigées. Ce n'est pas un projet parfait, c'est un projet honnête : il montre comment j'apprends et comment je résous des problèmes.

---

## Conseils pour l'oral

- **Ne lis pas** — connais la structure (accroche, parcours, quoi, choix, apprentissages, conclusion) et improvise les mots
- **Prépare 3 anecdotes** de debugging à raconter si on te pose des questions :
  - Le conteneur ECS qui ne pouvait pas pull depuis ECR (subnet privé sans accès internet)
  - Le circuit breaker Redis (arrêt du conteneur → l'API continue sans cache)
  - Le `uv` qui re-sync au runtime dans le Dockerfile (permission denied → contourné avec appel Python direct)
- **Ouvre GitHub** pendant le pitch si tu peux — montre le README, le pipeline CI vert, un fichier Terraform
- **Chronomètre-toi** — 5 minutes c'est court, entraîne-toi 3 fois à voix haute
