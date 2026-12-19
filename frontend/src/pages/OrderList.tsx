import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { fetchOrders } from "../api"
import type { Order } from "../types"

// Libellés lisibles pour chaque statut
const STATUS_LABELS: Record<string, string> = {
    pending: "⏳ En attente",
    confirmed: "✅ Confirmée",
    preparing: "👨‍🍳 En préparation",
    ready: "📦 Prête",
    delivered: "🚀 Livrée",
    cancelled: "❌ Annulée",
}

function OrderList() {
    const [orders, setOrders] = useState<Order[]>([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    useEffect(() => {
        fetchOrders()
            .then(data => setOrders(data))
            .catch(err => setError(err.message))
            .finally(() => setLoading(false))
    }, [])

    if (loading) return <p>Chargement...</p>
    if (error) return <p className="error">Erreur : {error}</p>

    return (
        <div>
            <Link to="/">← Retour aux restaurants</Link>
            <h1>📋 Mes commandes</h1>
            {orders.length === 0 ? (
                <p>Aucune commande pour le moment.</p>
            ) : (
                <ul style={{ listStyle: "none", padding: 0 }}>
                    {orders.map(order => (
                        <li key={order.id} className="card">
                            <div className="order-header">
                                <strong>Commande #{order.id}</strong>
                                <span>{STATUS_LABELS[order.status] ?? order.status}</span>
                            </div>
                            <p className="subtitle">
                                Client : {order.customer_name} — Total : {order.total.toFixed(2)} €
                            </p>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    )
}

export default OrderList
