-- Nettoyage des commandes
select
    id as order_id,
    restaurant_id,
    customer_name,
    status,
    total,
    created_at
from {{ source('raw', 'orders') }}
