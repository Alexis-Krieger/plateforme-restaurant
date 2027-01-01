# Pitch entretien — Analytics Engineer / Data Engineer confirmé

## Le fil rouge

> **Phrase-clé à placer naturellement** : « fiabilité des données en production »

---

## 1. Accroche (30s)

> Ça fait 7 ans que je travaille sur les flux de données. Chez Clariane, je gère les pipelines d'intégration en production — Pentaho, Blueway, des dizaines de flux entre systèmes métier. Idempotence, rejeu, gestion d'erreurs, contrats d'interface : c'est mon quotidien.

## 2. Le pivot (30s)

> J'ai réalisé que ce que je fais, c'est du Data Engineering — avec des outils d'une génération précédente. Alors j'ai construit un vrai projet avec la stack moderne : dbt, Airflow, Python, SQL, ClickHouse, le tout déployé sur AWS avec Terraform et un pipeline CI/CD automatisé. 20 étapes, du premier endpoint API jusqu'au dashboard Grafana en production.

## 3. La valeur ajoutée (1min)

> Ce que j'apporte, c'est la double compétence.
>
> J'ai 7 ans d'expérience sur la fiabilité des données en production. Je sais ce qui casse à 2h du matin quand un flux source change de format. Je sais mettre en place du rejeu, de l'idempotence, des alertes métier.
>
> Et j'ai la stack moderne : dbt pour les transformations SQL testées et documentées, Airflow pour l'orchestration, dlt pour l'extraction incrémentale, Python pour le scripting, Terraform pour l'infra. Ce n'est pas de la théorie — le projet est déployé, le code est public sur GitHub.
>
> Je ne suis pas un junior qui sort de bootcamp. Je suis quelqu'un qui modernise ses outils pour faire le même métier mieux.

## 4. Le projet concret (1min)

> Le pipeline data que j'ai construit :
>
> - **Extraction** : dlt depuis PostgreSQL, incrémentale, avec gestion des schémas
> - **Transformation** : dbt avec staging + marts, tests de qualité, documentation auto
> - **Stockage** : ClickHouse pour l'analytique colonnes, PostgreSQL pour le transactionnel
> - **Orchestration** : Airflow avec DAGs, retry, alertes
> - **Monitoring** : Grafana avec dashboards métier et alertes
> - **Infra** : AWS (ECS Fargate, RDS, CloudWatch), Terraform, CI/CD GitHub Actions
>
> Le tout avec de la sécurité intégrée : utilisateur dédié en base (moindre privilège), secrets gérés par OpenBao, audit CVE automatique.

---

## Réponses aux 3 questions clés

### « Pourquoi quittez-vous l'intégration ? »

> Je ne quitte pas l'intégration, je la modernise. Ce que je fais depuis 7 ans — rendre les données fiables entre les systèmes — c'est exactement ce que fait un Data Engineer. La différence c'est les outils : dbt au lieu de Pentaho, Airflow au lieu de planificateurs propriétaires, SQL testé au lieu de transformations en boîte noire.

### « Vous n'avez pas d'expérience prod sur dbt/Airflow ? »

> J'ai 7 ans d'expérience sur des pipelines de données en production. La logique est la même : extraction incrémentale, transformation, qualité, monitoring, rejeu en cas d'erreur. Ce qui change c'est la syntaxe, pas le raisonnement. Et j'ai un projet complet qui le prouve — pas un tuto, 20 phases construites bout à bout.

### « Prétentions salariales ? »

> Je suis actuellement à 55k€ package. C'est cohérent avec le poste visé — ce n'est pas une reconversion avec une prétention de junior, c'est une évolution logique avec 7 ans d'expérience sur la fiabilité des données.

---

## Ce qu'il ne faut JAMAIS dire

| ❌ Ne dis pas | ✅ Dis plutôt |
|---|---|
| « reconversion » | « évolution naturelle » |
| « j'ai fait le projet avec l'IA » | « j'ai construit le projet, je comprends chaque choix » |
| « je ne connais pas Snowflake » | « mon projet utilise ClickHouse, Snowflake c'est le prochain » |
| « je suis intégrateur » | « je suis développeur d'intégration / Data Engineer » |

---

## Conseils pour l'oral

- **Ne lis pas** — connais la structure (accroche, pivot, valeur, projet) et improvise
- **Prépare 3 anecdotes** techniques :
  - Un flux source qui a changé de format en prod → comment tu l'as détecté et rejoué
  - Le circuit breaker Redis (arrêt volontaire → l'API continue sans cache)
  - Le pipeline dlt + dbt + ClickHouse de bout en bout
- **Ouvre GitHub** pendant l'entretien si possible — montre le code, le pipeline CI vert, la doc dbt
- **Chronomètre-toi** — 3 minutes max pour le pitch, garde du temps pour les questions
