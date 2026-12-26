-- Nettoyage des items de menu
select
    id as item_id,
    restaurant_id,
    name as item_name,
    price,
    created_at
from {{ source('raw', 'menu_items') }}
