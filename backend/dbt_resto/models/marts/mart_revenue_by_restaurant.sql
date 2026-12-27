{{ config(materialized='table', order_by='(restaurant_name)', engine='MergeTree()') }}
-- CA et nombre de commandes par restaurant
select
    r.restaurant_name,
    count(o.order_id) as nb_commandes,
    sum(o.total) as chiffre_affaires,
    avg(o.total) as panier_moyen
from {{ ref('stg_orders') }} o
join {{ ref('stg_restaurants') }} r
    on o.restaurant_id = r.restaurant_id
group by r.restaurant_name
order by chiffre_affaires desc
