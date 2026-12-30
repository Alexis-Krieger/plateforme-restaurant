# Architecture C4 — Plateforme Restaurant

Diagrammes C4 (Context, Container, Component) mis à jour au fil des phases.
Visualisables dans VS Code avec l'extension "Markdown Preview Mermaid Support" ou sur https://mermaid.live

---

## Niveau 1 — System Context (vue d'ensemble)

Qui utilise le système et avec quoi il interagit.

```mermaid
graph TB
    subgraph ext [" "]
        workers["<b>Workers</b><br/><i>Traitement commandes (RabbitMQ)<br/>Notifications + Analytics (Kafka)</i>"]
    end

    subgraph data_ext [" "]
        data_platform["<b>Plateforme Data</b><br/><i>Pipeline ELT, entrepôt analytique<br/>orchestré par Airflow</i>"]
    end

    subgraph cloud_ext [" "]
        aws["<b>AWS Cloud</b><br/><i>ECS Fargate, ALB, RDS, ElastiCache<br/>Terraform (IaC) + CI/CD</i>"]
    end

    client(["<b>Client</b><br/><i>Consulte les restaurants<br/>passe des commandes</i>"])
    restaurateur(["<b>Restaurateur</b><br/><i>Gère son menu<br/>traite les commandes</i>"])
    plateforme["<b>Plateforme Restaurant</b><br/><i>Consulter des restaurants<br/>passer et suivre des commandes</i>"]

    client -- "Consulte, commande<br/>HTTPS" --> plateforme
    restaurateur -- "Gère le menu<br/>HTTPS" --> plateforme
    plateforme -- "Publie commandes<br/>RabbitMQ (AMQP)" --> workers
    plateforme -- "Publie événements<br/>Kafka" --> workers
    plateforme -- "Données source<br/>PostgreSQL" --> data_platform
    plateforme -- "Déployée sur<br/>VPC, RDS, ElastiCache" --> aws

    style plateforme fill:#438DD5,stroke:#2E6295,color:#fff
    style client fill:#08427B,stroke:#073B6F,color:#fff
    style restaurateur fill:#08427B,stroke:#073B6F,color:#fff
    style workers fill:#438DD5,stroke:#2E6295,color:#fff
    style data_platform fill:#438DD5,stroke:#2E6295,color:#fff
    style aws fill:#FF9900,stroke:#CC7A00,color:#fff
    style ext fill:none,stroke:none
    style data_ext fill:none,stroke:none
    style cloud_ext fill:none,stroke:none
```

> Bleu foncé = acteurs, bleu = système interne.

---

## Niveau 2 — Container (état actuel : Phases 1-20)

Les briques techniques déployées et leurs communications.

```mermaid
graph TB
    client(["<b>Client</b><br/><i>Navigateur web</i>"])

    subgraph plateforme ["Plateforme Restaurant"]
        spa["<b>Application React</b><br/><i>React / TypeScript / Nginx</i><br/>Interface web (conteneur)"]
        api["<b>API REST</b><br/><i>Python / FastAPI / Uvicorn</i><br/>Routes CRUD, règles métier, logs"]
        db[("<b>PostgreSQL 18</b><br/><i>resto_db</i><br/>Source de vérité")]
        keycloak["<b>Keycloak 26</b><br/><i>Docker / OAuth2 / OIDC</i><br/>Identité et rôles"]
        redis[("<b>Redis 7.4</b><br/><i>Docker</i><br/>Cache en mémoire")]
        s3mock[("<b>S3Mock</b><br/><i>Docker / Adobe</i><br/>Stockage objet (photos)")]
        rabbitmq[("<b>RabbitMQ 4</b><br/><i>Docker</i><br/>Messagerie asynchrone")]
        kafka[("<b>Kafka 4.0</b><br/><i>Docker / KRaft</i><br/>Bus d'événements")]
        worker["<b>Worker</b><br/><i>Python / pika</i><br/>Consomme les commandes"]
        notif_worker["<b>Notification Worker</b><br/><i>Python / confluent-kafka</i><br/>Emails via Kafka"]
        analytics_worker["<b>Analytics Worker</b><br/><i>Python / confluent-kafka</i><br/>Logs événements"]
        mailhog[("<b>MailHog</b><br/><i>Docker</i><br/>Capture emails (dev)")]
        opensearch[("<b>OpenSearch 2.19</b><br/><i>Docker</i><br/>Recherche textuelle")]
        scheduler["<b>Scheduler</b><br/><i>Python / APScheduler</i><br/>Purge + réindexation"]

        subgraph data_pipeline ["Pipeline Data (Phases 17-18)"]
            airflow["<b>Airflow</b><br/><i>Docker / LocalExecutor</i><br/>Orchestrateur DAG"]
            dlt["<b>dlt</b><br/><i>Python / dlt</i><br/>Extract-Load incrémental"]
            dbt["<b>dbt</b><br/><i>dbt-clickhouse</i><br/>Transform (SQL)"]
            clickhouse[("<b>ClickHouse 24.12</b><br/><i>Docker / MergeTree</i><br/>Entrepôt analytique OLAP")]
        end

        subgraph aws_infra ["Infrastructure AWS (Phases 19-20 — Terraform)"]
            vpc["<b>VPC</b><br/><i>10.0.0.0/16</i><br/>2 AZ, 4 subnets"]
            rds[("<b>RDS PostgreSQL 16</b><br/><i>db.t3.micro</i><br/>Subnet privé")]
            elasticache[("<b>ElastiCache Redis</b><br/><i>cache.t3.micro</i><br/>Subnet privé")]
            ecr["<b>ECR</b><br/><i>resto-api</i><br/>Registry Docker privé"]
            secrets["<b>Secrets Manager</b><br/><i>AWS</i><br/>Credentials chiffrés"]
            sg["<b>Security Groups</b><br/><i>ALB → API → DB/Cache</i><br/>Chaîne de confiance"]
            ecs["<b>ECS Fargate</b><br/><i>0.25 vCPU, 512 Mo</i><br/>Conteneur API"]
            alb_aws["<b>ALB</b><br/><i>Application Load Balancer</i><br/>Point d'entrée HTTP"]
            cloudwatch["<b>CloudWatch</b><br/><i>Logs + Dashboard</i><br/>Monitoring + alertes"]
        end
    end

    client -- "Navigue<br/>HTTP :80 (Nginx)" --> spa
    spa -- "Appels REST + JWT<br/>HTTP :8000 (JSON)" --> api
    spa -- "Login OIDC<br/>HTTP :8080" --> keycloak
    api -- "Vérifie JWT<br/>(clé publique, HTTP :8080)" --> keycloak
    api -- "Cache-aside<br/>GET/SET/DEL, port 6379" --> redis
    api -- "Upload/GET fichiers<br/>S3 API, port 9090" --> s3mock
    api -- "Publie messages<br/>AMQP, port 5672" --> rabbitmq
    api -- "Publie événements<br/>Kafka, port 9092" --> kafka
    rabbitmq -- "Consomme messages<br/>AMQP" --> worker
    kafka -- "Consomme événements<br/>group: notification" --> notif_worker
    kafka -- "Consomme événements<br/>group: analytics" --> analytics_worker
    worker -- "Envoie emails<br/>SMTP, port 1025" --> mailhog
    notif_worker -- "Envoie emails<br/>SMTP, port 1025" --> mailhog
    api -- "Indexe / recherche<br/>REST, port 9200" --> opensearch
    scheduler -- "Purge commandes<br/>psycopg3" --> db
    scheduler -- "Réindexe<br/>REST :9200" --> opensearch
    api -- "Lit / écrit<br/>psycopg3, port 5432" --> db
    airflow -- "Orchestre<br/>BashOperator" --> dlt
    airflow -- "Orchestre<br/>BashOperator" --> dbt
    dlt -- "Extrait données<br/>psycopg3, port 5432" --> db
    dlt -- "Charge raw<br/>TCP, port 9000" --> clickhouse
    dbt -- "Transform<br/>staging → marts" --> clickhouse
    grafana -- "Requête SQL<br/>port 9000" --> clickhouse
    sg -- "Autorise trafic<br/>ports 443→8000→5432/6379" --> vpc
    rds -- "PostgreSQL managé<br/>port 5432" --> vpc
    elasticache -- "Redis managé<br/>port 6379" --> vpc
    ecr -- "Stocke images Docker<br/>resto-api" --> ecs
    secrets -- "Fournit credentials<br/>API AWS" --> rds
    client -- "HTTP :80" --> alb_aws
    alb_aws -- "Route trafic<br/>port 8000" --> ecs
    ecs -- "Lit/écrit<br/>psycopg3" --> rds
    ecs -- "Cache<br/>Redis" --> elasticache
    ecs -- "Logs JSON" --> cloudwatch

    style client fill:#08427B,stroke:#073B6F,color:#fff
    style spa fill:#438DD5,stroke:#2E6295,color:#fff
    style api fill:#438DD5,stroke:#2E6295,color:#fff
    style db fill:#438DD5,stroke:#2E6295,color:#fff
    style keycloak fill:#438DD5,stroke:#2E6295,color:#fff
    style redis fill:#438DD5,stroke:#2E6295,color:#fff
    style s3mock fill:#438DD5,stroke:#2E6295,color:#fff
    style rabbitmq fill:#438DD5,stroke:#2E6295,color:#fff
    style worker fill:#438DD5,stroke:#2E6295,color:#fff
    style kafka fill:#438DD5,stroke:#2E6295,color:#fff
    style notif_worker fill:#438DD5,stroke:#2E6295,color:#fff
    style analytics_worker fill:#438DD5,stroke:#2E6295,color:#fff
    style mailhog fill:#438DD5,stroke:#2E6295,color:#fff
    style opensearch fill:#438DD5,stroke:#2E6295,color:#fff
    style scheduler fill:#438DD5,stroke:#2E6295,color:#fff
    style airflow fill:#438DD5,stroke:#2E6295,color:#fff
    style dlt fill:#438DD5,stroke:#2E6295,color:#fff
    style dbt fill:#438DD5,stroke:#2E6295,color:#fff
    style clickhouse fill:#438DD5,stroke:#2E6295,color:#fff
    style vpc fill:#FF9900,stroke:#CC7A00,color:#fff
    style rds fill:#FF9900,stroke:#CC7A00,color:#fff
    style elasticache fill:#FF9900,stroke:#CC7A00,color:#fff
    style ecr fill:#FF9900,stroke:#CC7A00,color:#fff
    style secrets fill:#FF9900,stroke:#CC7A00,color:#fff
    style sg fill:#FF9900,stroke:#CC7A00,color:#fff
    style ecs fill:#FF9900,stroke:#CC7A00,color:#fff
    style alb_aws fill:#FF9900,stroke:#CC7A00,color:#fff
    style cloudwatch fill:#FF9900,stroke:#CC7A00,color:#fff
    style data_pipeline fill:#f5f5ff,stroke:#99a,color:#333
    style aws_infra fill:#FFF3E0,stroke:#FF9900,color:#333
    style plateforme fill:#eee,stroke:#aaa,color:#333
```

### Containers à venir (architecture cible)

```mermaid
graph TB
    client(["<b>Client</b><br/><i>Navigateur web</i>"])

    subgraph plateforme ["Plateforme Restaurant"]
        direction TB

        subgraph frontend ["Frontend"]
            spa["<b>Application React</b><br/><i>React / TS / Vite</i>"]
        end

        subgraph backend ["Backend"]
            api["<b>API REST</b><br/><i>FastAPI</i>"]
            worker["<b>Workers</b><br/><i>Python</i><br/>Paiement"]
            notif_svc["<b>Notifications</b><br/><i>Python</i><br/>Email/SMS"]
            scheduler["<b>Ordonnanceur</b><br/><i>Python</i><br/>Purge"]
        end

        subgraph data ["Données"]
            db[("<b>PostgreSQL</b>")]
            redis[("<b>Redis</b><br/>Cache + sessions")]
            s3[("<b>S3</b><br/>Photos")]
            opensearch[("<b>OpenSearch</b><br/>Recherche")]
        end

        subgraph messaging ["Messagerie"]
            rabbitmq["<b>RabbitMQ</b><br/>Tâches async"]
            kafka["<b>Kafka</b><br/>Événements"]
        end

        subgraph security ["Sécurité"]
            keycloak["<b>Keycloak</b><br/>OAuth2/OIDC"]
            openbao["<b>OpenBao</b><br/>Secrets"]
        end

        subgraph analytics ["Analytics"]
            airflow["<b>Airflow</b><br/>Orchestration DAG"]
            dlt["<b>dlt</b><br/>Extract-Load"]
            dbt["<b>dbt</b><br/>Transform SQL"]
            clickhouse_cible["<b>ClickHouse</b><br/>OLAP"]
        end
    end

    client --> spa
    spa -- "REST/JSON" --> api
    api --> db
    api --> redis
    api --> s3
    api -- "Publie tâche" --> rabbitmq
    rabbitmq -- "Consomme" --> worker
    api -- "Publie événement" --> kafka
    kafka -- "Consomme" --> notif_svc
    api --> opensearch
    api -- "Valide JWT" --> keycloak
    api -- "Récupère secrets" --> openbao
    airflow -- "Orchestre" --> dlt
    airflow -- "Orchestre" --> dbt
    dlt -- "Extrait" --> db
    dlt -- "Charge" --> clickhouse_cible
    dbt -- "Transform" --> clickhouse_cible

    style client fill:#08427B,stroke:#073B6F,color:#fff
    style spa fill:#438DD5,stroke:#2E6295,color:#fff
    style api fill:#438DD5,stroke:#2E6295,color:#fff
    style worker fill:#438DD5,stroke:#2E6295,color:#fff
    style notif_svc fill:#438DD5,stroke:#2E6295,color:#fff
    style scheduler fill:#438DD5,stroke:#2E6295,color:#fff
    style db fill:#438DD5,stroke:#2E6295,color:#fff
    style redis fill:#438DD5,stroke:#2E6295,color:#fff
    style s3 fill:#438DD5,stroke:#2E6295,color:#fff
    style opensearch fill:#438DD5,stroke:#2E6295,color:#fff
    style rabbitmq fill:#438DD5,stroke:#2E6295,color:#fff
    style kafka fill:#438DD5,stroke:#2E6295,color:#fff
    style keycloak fill:#438DD5,stroke:#2E6295,color:#fff
    style openbao fill:#438DD5,stroke:#2E6295,color:#fff
    style airflow fill:#438DD5,stroke:#2E6295,color:#fff
    style dlt fill:#438DD5,stroke:#2E6295,color:#fff
    style dbt fill:#438DD5,stroke:#2E6295,color:#fff
    style clickhouse_cible fill:#438DD5,stroke:#2E6295,color:#fff
```

---

## Niveau 3 — Component : API REST (Phases 1-16)

Les composants internes du container API.

```mermaid
graph TB
    spa["<b>Frontend React</b>"]
    db[("<b>PostgreSQL 18</b><br/>resto_db")]
    keycloak["<b>Keycloak 26</b><br/>OAuth2/OIDC"]
    redis_ext[("<b>Redis 7.4</b><br/>Cache")]
    s3_ext[("<b>S3Mock</b><br/>Stockage objet")]
    rabbitmq_ext[("<b>RabbitMQ 4</b><br/>Messagerie")]
    kafka_ext[("<b>Kafka 4.0</b><br/>Bus d'événements")]
    opensearch_ext[("<b>OpenSearch 2.19</b><br/>Recherche textuelle")]

    subgraph api ["API REST (FastAPI)"]
        main["<b>main.py</b><br/><i>FastAPI App</i><br/>11 endpoints REST<br/>CORS, erreurs, auth, cache, upload"]
        auth["<b>auth.py</b><br/><i>python-jose</i><br/>Vérification JWT, rôles"]
        cache["<b>cache.py</b><br/><i>redis-py</i><br/>Cache-aside (get/set/delete)"]
        storage["<b>storage.py</b><br/><i>boto3</i><br/>Upload/get/delete S3"]
        messaging["<b>messaging.py</b><br/><i>pika</i><br/>Publish messages AMQP"]
        events["<b>events.py</b><br/><i>confluent-kafka</i><br/>Publish événements Kafka"]
        search["<b>search.py</b><br/><i>opensearch-py</i><br/>Index/recherche full-text"]
        schemas["<b>schemas.py</b><br/><i>Pydantic</i><br/>Contrat d'échange API"]
        models["<b>models.py</b><br/><i>SQLAlchemy</i><br/>Restaurant, MenuItem, Order"]
        database["<b>database.py</b><br/><i>SQLAlchemy</i><br/>Engine, session, DI"]
        config["<b>config.py</b><br/><i>pydantic-settings</i><br/>Configuration par env vars (DB, Keycloak, Redis, S3, RabbitMQ, Kafka, SMTP, OpenSearch)"]
    end

    worker_ext["<b>worker.py</b><br/><i>pika + smtplib</i><br/>Consomme order_created<br/>Envoie emails"]
    notif_ext["<b>notification_worker.py</b><br/><i>confluent-kafka + smtplib</i><br/>Consomme order-events<br/>Envoie emails"]
    analytics_ext["<b>analytics_worker.py</b><br/><i>confluent-kafka</i><br/>Consomme order-events<br/>Logs analytics"]
    scheduler_ext["<b>scheduler.py</b><br/><i>APScheduler</i><br/>Purge + réindexation"]
    mailhog_ext[("<b>MailHog</b><br/>SMTP dev")]

    spa -- "HTTP REST/JSON + Bearer token" --> main
    main -- "Depends(get_current_user)<br/>Depends(require_role)" --> auth
    main -- "cache_get / cache_set<br/>cache_delete" --> cache
    main -- "upload_file / get_file" --> storage
    main -- "publish_message" --> messaging
    main -- "publish_event" --> events
    main -- "index_restaurant<br/>search_restaurants" --> search
    auth -- "Clé publique JWKS<br/>HTTP :8080" --> keycloak
    auth -- "Lit keycloak_url" --> config
    cache -- "GET/SET/DEL<br/>TCP :6379" --> redis_ext
    cache -- "Lit redis_url" --> config
    storage -- "S3 API<br/>TCP :9090" --> s3_ext
    messaging -- "AMQP<br/>TCP :5672" --> rabbitmq_ext
    events -- "Kafka<br/>TCP :9092" --> kafka_ext
    rabbitmq_ext -- "Consomme order_created" --> worker_ext
    kafka_ext -- "group: notification" --> notif_ext
    kafka_ext -- "group: analytics" --> analytics_ext
    worker_ext -- "SMTP<br/>TCP :1025" --> mailhog_ext
    notif_ext -- "SMTP<br/>TCP :1025" --> mailhog_ext
    messaging -- "Lit rabbitmq_url" --> config
    events -- "Lit kafka_bootstrap_servers" --> config
    search -- "REST API<br/>TCP :9200" --> opensearch_ext
    search -- "Lit opensearch_url" --> config
    scheduler_ext -- "Purge<br/>psycopg3" --> db
    scheduler_ext -- "reindex_all()<br/>REST :9200" --> opensearch_ext
    storage -- "Lit s3_url, s3_bucket" --> config
    main -- "Valide entrées/sorties" --> schemas
    main -- "CRUD via session" --> models
    models -- "Hérite de Base" --> database
    database -- "Lit database_url" --> config
    database -- "psycopg3<br/>TCP :5432" --> db

    style spa fill:#08427B,stroke:#073B6F,color:#fff
    style db fill:#438DD5,stroke:#2E6295,color:#fff
    style keycloak fill:#438DD5,stroke:#2E6295,color:#fff
    style redis_ext fill:#438DD5,stroke:#2E6295,color:#fff
    style s3_ext fill:#438DD5,stroke:#2E6295,color:#fff
    style rabbitmq_ext fill:#438DD5,stroke:#2E6295,color:#fff
    style worker_ext fill:#85BBF0,stroke:#5A9BD5,color:#000
    style main fill:#85BBF0,stroke:#5A9BD5,color:#000
    style storage fill:#85BBF0,stroke:#5A9BD5,color:#000
    style messaging fill:#85BBF0,stroke:#5A9BD5,color:#000
    style auth fill:#85BBF0,stroke:#5A9BD5,color:#000
    style cache fill:#85BBF0,stroke:#5A9BD5,color:#000
    style schemas fill:#85BBF0,stroke:#5A9BD5,color:#000
    style models fill:#85BBF0,stroke:#5A9BD5,color:#000
    style database fill:#85BBF0,stroke:#5A9BD5,color:#000
    style config fill:#85BBF0,stroke:#5A9BD5,color:#000
    style events fill:#85BBF0,stroke:#5A9BD5,color:#000
    style search fill:#85BBF0,stroke:#5A9BD5,color:#000
    style kafka_ext fill:#438DD5,stroke:#2E6295,color:#fff
    style opensearch_ext fill:#438DD5,stroke:#2E6295,color:#fff
    style notif_ext fill:#85BBF0,stroke:#5A9BD5,color:#000
    style analytics_ext fill:#85BBF0,stroke:#5A9BD5,color:#000
    style scheduler_ext fill:#85BBF0,stroke:#5A9BD5,color:#000
    style mailhog_ext fill:#438DD5,stroke:#2E6295,color:#fff
    style api fill:#eee,stroke:#aaa,color:#333
```

## Niveau 3 — Component : Pipeline Data (Phases 17-18)

Les composants internes du pipeline ELT analytique.

```mermaid
graph TB
    db[("<b>PostgreSQL 18</b><br/>resto_db (OLTP)")]
    clickhouse[("<b>ClickHouse 24.12</b><br/>resto_analytics (OLAP)")]

    subgraph airflow_svc ["Airflow (Docker)"]
        dag["<b>resto_elt_dag.py</b><br/><i>DAG 3 étapes</i><br/>schedule @daily, retry 2x"]
    end

    subgraph extract_load ["Extract-Load (dlt)"]
        elt_script["<b>elt_pipeline_dlt.py</b><br/><i>dlt + psycopg3</i><br/>3 tables, curseur created_at"]
    end

    subgraph transform ["Transform (dbt)"]
        stg_restaurants["<b>stg_restaurants</b><br/><i>view</i><br/>Renommage colonnes"]
        stg_menu_items["<b>stg_menu_items</b><br/><i>view</i><br/>Renommage colonnes"]
        stg_orders["<b>stg_orders</b><br/><i>view</i><br/>Renommage colonnes"]
        mart_revenue["<b>mart_revenue_by_restaurant</b><br/><i>table</i><br/>CA, nb commandes, panier moyen"]
        mart_orders["<b>mart_orders_per_day</b><br/><i>table</i><br/>Commandes et CA par jour"]
        mart_items["<b>mart_top_items</b><br/><i>table</i><br/>Plats par restaurant"]
        sources_yml["<b>sources.yml</b><br/><i>Déclaration sources raw</i>"]
        schema_yml["<b>schema.yml</b><br/><i>Tests dbt</i><br/>unique, not_null, accepted_values"]
    end

    dag -- "Étape 1 : BashOperator<br/>python scripts/elt_pipeline_dlt.py" --> elt_script
    dag -- "Étape 2 : BashOperator<br/>dbt run" --> stg_restaurants
    dag -- "Étape 3 : BashOperator<br/>dbt test" --> schema_yml
    elt_script -- "Extrait<br/>psycopg3, port 5432" --> db
    elt_script -- "Charge schema raw<br/>chargement incrémental" --> clickhouse
    stg_restaurants -- "Lit raw.restaurants" --> sources_yml
    stg_menu_items -- "Lit raw.menu_items" --> sources_yml
    stg_orders -- "Lit raw.orders" --> sources_yml
    sources_yml -- "Pointe vers<br/>schema raw" --> clickhouse
    mart_revenue -- "ref(stg_restaurants)<br/>ref(stg_orders)" --> stg_restaurants
    mart_revenue -- "ref(stg_orders)" --> stg_orders
    mart_orders -- "ref(stg_orders)" --> stg_orders
    mart_items -- "ref(stg_menu_items)" --> stg_menu_items

    style db fill:#438DD5,stroke:#2E6295,color:#fff
    style clickhouse fill:#438DD5,stroke:#2E6295,color:#fff
    style dag fill:#85BBF0,stroke:#5A9BD5,color:#000
    style elt_script fill:#85BBF0,stroke:#5A9BD5,color:#000
    style stg_restaurants fill:#85BBF0,stroke:#5A9BD5,color:#000
    style stg_menu_items fill:#85BBF0,stroke:#5A9BD5,color:#000
    style stg_orders fill:#85BBF0,stroke:#5A9BD5,color:#000
    style mart_revenue fill:#85BBF0,stroke:#5A9BD5,color:#000
    style mart_orders fill:#85BBF0,stroke:#5A9BD5,color:#000
    style mart_items fill:#85BBF0,stroke:#5A9BD5,color:#000
    style sources_yml fill:#85BBF0,stroke:#5A9BD5,color:#000
    style schema_yml fill:#85BBF0,stroke:#5A9BD5,color:#000
    style airflow_svc fill:#eee,stroke:#aaa,color:#333
    style extract_load fill:#eee,stroke:#aaa,color:#333
    style transform fill:#eee,stroke:#aaa,color:#333
```

---

## Niveau 3 — Component : Frontend React (Phases 2-3)

```mermaid
graph TB
    api["<b>API REST</b><br/>FastAPI"]
    keycloak["<b>Keycloak 26</b><br/>OAuth2/OIDC"]

    subgraph spa ["Frontend React"]
        main_tsx["<b>main.tsx</b><br/><i>Point d'entrée</i><br/>Init Keycloak avant React"]
        kc["<b>keycloak.ts</b><br/><i>keycloak-js</i><br/>Config client OIDC"]
        app["<b>App.tsx</b><br/><i>React Router</i><br/>Routeur + nav + déconnexion"]
        restaurant_list["<b>RestaurantList.tsx</b><br/>Page liste restaurants<br/>+ barre de recherche"]
        restaurant_detail["<b>RestaurantDetail.tsx</b><br/>Page menu + commande"]
        order_list["<b>OrderList.tsx</b><br/>Page historique"]
        api_mod["<b>api.ts</b><br/><i>fetch + Bearer</i><br/>Connecteur HTTP"]
        types["<b>types.ts</b><br/><i>TypeScript</i><br/>Types miroirs Pydantic"]
    end

    main_tsx -- "init() login-required" --> kc
    kc -- "Login OIDC<br/>HTTP :8080" --> keycloak
    main_tsx -- "Monte après auth" --> app
    app -- "tokenParsed<br/>logout()" --> kc
    app -- "Route /" --> restaurant_list
    app -- "Route /restaurants/:id" --> restaurant_detail
    app -- "Route /orders" --> order_list
    restaurant_list -- "fetchRestaurants()<br/>searchRestaurants()" --> api_mod
    restaurant_detail -- "fetchRestaurant()<br/>fetchMenuItems()<br/>createOrder()<br/>uploadPhoto()" --> api_mod
    order_list -- "fetchOrders()" --> api_mod
    api_mod -- "Lit token" --> kc
    api_mod -- "HTTP + Bearer<br/>JSON :8000" --> api

    style api fill:#438DD5,stroke:#2E6295,color:#fff
    style keycloak fill:#438DD5,stroke:#2E6295,color:#fff
    style main_tsx fill:#85BBF0,stroke:#5A9BD5,color:#000
    style kc fill:#85BBF0,stroke:#5A9BD5,color:#000
    style app fill:#85BBF0,stroke:#5A9BD5,color:#000
    style restaurant_list fill:#85BBF0,stroke:#5A9BD5,color:#000
    style restaurant_detail fill:#85BBF0,stroke:#5A9BD5,color:#000
    style order_list fill:#85BBF0,stroke:#5A9BD5,color:#000
    style api_mod fill:#85BBF0,stroke:#5A9BD5,color:#000
    style types fill:#85BBF0,stroke:#5A9BD5,color:#000
    style spa fill:#eee,stroke:#aaa,color:#333
```

---

## Niveau 3 — Component : Infrastructure Terraform (Phases 19-20)

Les modules Terraform et les ressources AWS provisionnées.

```mermaid
graph TB
    terraform["<b>Terraform CLI</b><br/><i>v1.17+ / HCL</i><br/>terraform plan / apply / destroy"]

    subgraph infra ["infra/ (racine Terraform)"]
        versions["<b>versions.tf</b><br/><i>Contraintes versions</i><br/>Terraform ≥ 1.5, AWS ~> 5.0"]
        main_tf["<b>main.tf</b><br/><i>Provider + modules</i><br/>Orchestre les 3 modules"]
        variables["<b>variables.tf</b><br/><i>Inputs</i><br/>db_password, alert_email"]
        security_tf["<b>security.tf</b><br/><i>4 Security Groups</i><br/>ALB → API → DB/Cache"]
        ecr_tf["<b>ecr.tf</b><br/><i>ECR Repository</i><br/>resto-api, scan_on_push"]
        secrets_tf["<b>secrets.tf</b><br/><i>Secrets Manager</i><br/>resto/db-password"]
        outputs_tf["<b>outputs.tf</b><br/><i>Valeurs exposées</i><br/>VPC ID, endpoints, ALB DNS"]
        ecs_tf["<b>ecs.tf</b><br/><i>ECS Cluster + Service</i><br/>Fargate, task definition, logs"]
        alb_tf["<b>alb.tf</b><br/><i>Load Balancer</i><br/>ALB, target group, listener"]
        iam_tf["<b>iam.tf</b><br/><i>IAM Role</i><br/>ECS execution (ECR + logs)"]
        monitoring_tf["<b>monitoring.tf</b><br/><i>Monitoring</i><br/>Dashboard, alarmes, SNS"]
        autoscaling_tf["<b>autoscaling.tf</b><br/><i>Auto-scaling</i><br/>Target Tracking CPU 70%"]

        subgraph mod_vpc ["Module VPC"]
            vpc_main["<b>main.tf</b><br/>VPC 10.0.0.0/16<br/>2 subnets publics<br/>2 subnets privés<br/>IGW + route table"]
            vpc_vars["<b>variables.tf</b><br/>project_name, vpc_cidr"]
            vpc_out["<b>outputs.tf</b><br/>vpc_id, subnet_ids"]
        end

        subgraph mod_db ["Module Database"]
            db_main["<b>main.tf</b><br/>DB Subnet Group<br/>RDS PostgreSQL 16<br/>db.t3.micro"]
            db_vars["<b>variables.tf</b><br/>project_name, subnet_ids<br/>security_group_id, db_password"]
            db_out["<b>outputs.tf</b><br/>endpoint, port"]
        end

        subgraph mod_cache ["Module Cache"]
            cache_main["<b>main.tf</b><br/>Subnet Group<br/>ElastiCache Redis<br/>cache.t3.micro"]
            cache_vars["<b>variables.tf</b><br/>project_name, subnet_ids<br/>security_group_id"]
            cache_out["<b>outputs.tf</b><br/>endpoint, port"]
        end
    end

    subgraph aws ["AWS Cloud (eu-north-1)"]
        aws_vpc["<b>VPC</b><br/>10.0.0.0/16"]
        aws_rds[("<b>RDS PostgreSQL</b>")]
        aws_redis[("<b>ElastiCache Redis</b>")]
        aws_ecr["<b>ECR</b><br/>resto-api"]
        aws_secrets["<b>Secrets Manager</b>"]
        aws_ecs["<b>ECS Fargate</b><br/>0.25 vCPU, 512 Mo"]
        aws_alb["<b>ALB</b><br/>HTTP :80"]
        aws_cw["<b>CloudWatch</b><br/>Logs + Dashboard + Alarmes"]
        aws_sns["<b>SNS</b><br/>Alertes e-mail"]
    end

    terraform -- "terraform init/plan/apply" --> main_tf
    main_tf -- "module.vpc" --> vpc_main
    main_tf -- "module.database" --> db_main
    main_tf -- "module.cache" --> cache_main
    main_tf -- "Security Groups" --> security_tf
    main_tf -- "ECR" --> ecr_tf
    main_tf -- "Secrets" --> secrets_tf
    ecs_tf -- "ECS Cluster + Service" --> main_tf
    alb_tf -- "Load Balancer" --> main_tf
    iam_tf -- "Rôle execution" --> main_tf
    monitoring_tf -- "Dashboard + Alarmes" --> main_tf
    autoscaling_tf -- "Auto-scaling" --> main_tf
    vpc_main -- "Provisionne" --> aws_vpc
    db_main -- "Provisionne" --> aws_rds
    cache_main -- "Provisionne" --> aws_redis
    ecr_tf -- "Provisionne" --> aws_ecr
    secrets_tf -- "Provisionne" --> aws_secrets
    ecs_tf -- "Provisionne" --> aws_ecs
    alb_tf -- "Provisionne" --> aws_alb
    monitoring_tf -- "Provisionne" --> aws_cw
    monitoring_tf -- "Provisionne" --> aws_sns
    security_tf -- "Protège" --> aws_vpc
    aws_alb -- "Route trafic" --> aws_ecs
    aws_ecs -- "Logs JSON" --> aws_cw
    aws_cw -- "Alarmes" --> aws_sns

    style terraform fill:#08427B,stroke:#073B6F,color:#fff
    style versions fill:#85BBF0,stroke:#5A9BD5,color:#000
    style main_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style variables fill:#85BBF0,stroke:#5A9BD5,color:#000
    style security_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style ecr_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style secrets_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style outputs_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style ecs_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style alb_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style iam_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style monitoring_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style autoscaling_tf fill:#85BBF0,stroke:#5A9BD5,color:#000
    style vpc_main fill:#85BBF0,stroke:#5A9BD5,color:#000
    style vpc_vars fill:#85BBF0,stroke:#5A9BD5,color:#000
    style vpc_out fill:#85BBF0,stroke:#5A9BD5,color:#000
    style db_main fill:#85BBF0,stroke:#5A9BD5,color:#000
    style db_vars fill:#85BBF0,stroke:#5A9BD5,color:#000
    style db_out fill:#85BBF0,stroke:#5A9BD5,color:#000
    style cache_main fill:#85BBF0,stroke:#5A9BD5,color:#000
    style cache_vars fill:#85BBF0,stroke:#5A9BD5,color:#000
    style cache_out fill:#85BBF0,stroke:#5A9BD5,color:#000
    style aws_vpc fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_rds fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_redis fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_ecr fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_secrets fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_ecs fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_alb fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_cw fill:#FF9900,stroke:#CC7A00,color:#fff
    style aws_sns fill:#FF9900,stroke:#CC7A00,color:#fff
    style infra fill:#eee,stroke:#aaa,color:#333
    style mod_vpc fill:#f5f5ff,stroke:#99a,color:#333
    style mod_db fill:#f5f5ff,stroke:#99a,color:#333
    style mod_cache fill:#f5f5ff,stroke:#99a,color:#333
    style aws fill:#FFF3E0,stroke:#FF9900,color:#333
```

---

## Légende des couleurs

| Couleur | Signification |
|---------|---------------|
| Bleu foncé `#08427B` | Acteur / système externe |
| Bleu `#438DD5` | Container (brique déployable) |
| Bleu clair `#85BBF0` | Component (module interne) |
| Orange `#FF9900` | Ressource AWS Cloud |
| Gris `#999` | Système externe à venir |

## Historique des mises à jour

| Date | Phase | Changement |
|------|-------|------------|
| 2026-11-16 | 1 | Diagrammes initiaux : Context, Container (API + DB), Component API |
| 2026-11-17 | 2 | Ajout Container frontend, Component frontend, architecture cible. Retour à Mermaid |
| 2026-11-21 | 3 | Ajout Keycloak dans Container (état actuel), auth.py dans Component API. Flux JWT |
| 2026-11-24 | 4 | Ajout Redis dans Container, cache.py dans Component API. Flux cache-aside |
| 2026-11-28 | 5 | Ajout S3Mock dans Container, storage.py dans Component API. Upload/proxy photos |
| 2026-11-28 | 6 | Ajout RabbitMQ dans Container, messaging.py dans Component API. Worker consommateur + MailHog (emails dev) |
| 2026-11-28 | 7 | Ajout Kafka dans Container, events.py dans Component API. Notification + analytics workers (2 consumer groups) |
| 2026-12-02 | 8 | Ajout OpenSearch dans Container, search.py dans Component API. Barre de recherche frontend |
| 2026-12-02 | 9 | Ajout Scheduler dans Container, scheduler.py dans Component. Purge commandes + réindexation périodique |
| 2026-12-08 | 10 | Conteneurisation Docker Compose. Frontend via Nginx (:80). config.py → pydantic-settings (env vars). Tous les services orchestrés par compose.yaml |
| 2026-12-13 | 11 | Migration vers Kubernetes (minikube). 14 manifestes dans k8s/. Namespace, Deployments, StatefulSet (PostgreSQL+PVC), Services, ConfigMap, Secret, Ingress. Scaling et self-healing validés |
| 2026-12-13 | 12 | Exposition réseau. DNS local (hosts), TLS (mkcert), Reverse proxy Nginx (TLS termination), Security headers (HSTS, X-Frame-Options, CSP...), Rate limiting (429), Cache headers (CDN-ready) |
| 2026-12-14 | 13 | Gestion des secrets avec OpenBao. Secrets centralisés (database, keycloak, rabbitmq), config.py lit les credentials via hvac, script d'init automatique, mot de passe retiré de compose.yaml (7→1) |
| 2026-12-15 | 14 | Observabilité. Logs structurés JSON (python-json-logger), métriques Prometheus (prometheus-fastapi-instrumentator), dashboard Grafana (4 signaux dorés), health checks approfondis (PostgreSQL + Redis), healthcheck Docker |
| 2026-12-19 | 15 | Haute disponibilité et résilience. Retry avec backoff (tenacity), circuit breaker (pybreaker), timeouts Redis, dégradation gracieuse (cache → None si Redis down). Concepts réplication/failover |
| 2026-12-21 | 16 | CI/CD et DevSecOps. Pipeline GitHub Actions (lint ruff, audit pip-audit, tests pytest, build Docker, push GHCR). Migration python-jose → PyJWT (CVE). Dégradation gracieuse OpenSearch/Kafka/RabbitMQ |
| 2026-12-26 | 17 | Data Engineering. Pipeline ELT : dlt (extract-load incrémental PostgreSQL → DuckDB), dbt (staging views + marts tables), Airflow (orchestration DAG 3 étapes, Docker Compose). Nouveau diagramme Component Pipeline Data |
| 2026-12-27 | 18 | Data Warehouse. DuckDB remplacé par ClickHouse (MergeTree, stockage colonne). dbt-clickhouse, marts en table MergeTree avec ORDER BY. Dashboard Grafana (3 panels : barres CA, time series, KPIs). Alerting métier (CA quotidien). Datasource ClickHouse dans Grafana |
| 2026-12-27 | 19 | Infrastructure as Code. Terraform + AWS : VPC (2 AZ, 4 subnets), 4 Security Groups (chaîne ALB→API→DB/Cache), RDS PostgreSQL 16, ElastiCache Redis, ECR (registry Docker), Secrets Manager. Refactoring en 3 modules (vpc, database, cache). Nouveau diagramme Component Infrastructure Terraform. Couleur orange pour les ressources AWS |
| 2026-12-30 | 20 | Déploiement Cloud. Dockerfile.prod multi-stage (user non-root), ECS Fargate (0.25 vCPU, 512 Mo), ALB (load balancer HTTP), CI/CD GitHub Actions → ECR → ECS, CloudWatch logs + dashboard + alarmes (CPU, 5xx), SNS alertes e-mail, auto-scaling Target Tracking (1-3 tâches, cible CPU 70%). Ajout ECS, ALB, CloudWatch dans Container diagram |
