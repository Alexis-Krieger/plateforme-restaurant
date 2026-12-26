-- Nettoyage des restaurants : sélection des colonnes utiles
select
    id as restaurant_id,
    name as restaurant_name,
    address,
    created_at
from {{ source('raw', 'restaurants') }}
