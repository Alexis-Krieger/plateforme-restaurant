// Connecteur centralisé vers l'API — toutes les requêtes passent par ici
// Le token Keycloak est ajouté automatiquement à chaque appel
import keycloak from "./keycloak";
import type { Restaurant, MenuItem, Order } from "./types";

const API_BASE = "/api";

// En-têtes d'authentification — le token est récupéré depuis l'instance Keycloak
function authHeaders(): Record<string, string> {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (keycloak.token) {
        headers["Authorization"] = `Bearer ${keycloak.token}`;
    }
    return headers;
}

export async function fetchRestaurants(): Promise<Restaurant[]> {
    const res = await fetch(`${API_BASE}/restaurants`);
    if (!res.ok) throw new Error("Erreur lors du chargement des restaurants");
    return res.json();
}

export async function fetchRestaurant(id: number): Promise<Restaurant> {
    const res = await fetch(`${API_BASE}/restaurants/${id}`);
    if (!res.ok) throw new Error("Erreur lors du chargement du restaurant");
    return res.json();
}

export async function searchRestaurants(query: string): Promise<any[]> {
    const response = await fetch(`${API_BASE}/search?q=${encodeURIComponent(query)}`, {
        headers: { Authorization: `Bearer ${keycloak.token}` },
    });
    if (!response.ok) throw new Error("Erreur de recherche");
    return response.json();
}

export async function fetchMenuItems(restaurantId: number): Promise<MenuItem[]> {
    const res = await fetch(`${API_BASE}/restaurants/${restaurantId}/menu-items`);
    if (!res.ok) throw new Error("Erreur lors du chargement du menu");
    return res.json();
}

export async function createOrder(
    restaurantId: number,
    customerName: string,
    total: number
): Promise<Order> {
    const res = await fetch(`${API_BASE}/orders`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
            restaurant_id: restaurantId,
            customer_name: customerName,
            total: total,
        }),
    });
    if (!res.ok) throw new Error("Erreur lors de la création de la commande");
    return res.json();
}

export async function fetchOrders(): Promise<Order[]> {
    const res = await fetch(`${API_BASE}/orders`, {
        headers: authHeaders(),
    });
    if (!res.ok) throw new Error("Erreur lors du chargement des commandes");
    return res.json();
}

export async function uploadPhoto(itemId: number, file: File): Promise<{ image_key: string }> {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(`${API_BASE}/menu-items/${itemId}/photo`, {
        method: "POST",
        headers: {
            Authorization: `Bearer ${keycloak.token}`,
        },
        body: formData,
    });

    if (!response.ok) throw new Error("Erreur lors de l'upload");
    return response.json();
}