{{ config(materialized='table', order_by='(jour)', engine='MergeTree()') }}
-- Nombre de commandes et CA par jour
select
    cast(o.created_at as date) as jour,
    count(o.order_id) as nb_commandes,
    sum(o.total) as chiffre_affaires
from {{ ref('stg_orders') }} o
group by jour
order by jour
