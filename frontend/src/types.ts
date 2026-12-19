// Types miroirs des schémas Pydantic du backend
// C'est le contrat d'interface côté frontend

export interface Restaurant {
    id: number
    name: string
    address: string
    created_at: string
}

export interface MenuItem {
    id: number
    restaurant_id: number
    name: string
    price: number
    image_key: string | null
    created_at: string
}

export type OrderStatus =
    | "pending"
    | "confirmed"
    | "preparing"
    | "ready"
    | "delivered"
    | "cancelled"

export interface Order {
    id: number
    restaurant_id: number
    customer_name: string
    status: OrderStatus
    total: number
    created_at: string
}

