{{ config(materialized='table', order_by='(restaurant_name, item_name)', engine='MergeTree()') }}-- Plats disponibles par restaurant
select
    r.restaurant_name,
    m.item_name,
    m.price
from {{ ref('stg_menu_items') }} m
join {{ ref('stg_restaurants') }} r
    on m.restaurant_id = r.restaurant_id
order by r.restaurant_name, m.price desc
