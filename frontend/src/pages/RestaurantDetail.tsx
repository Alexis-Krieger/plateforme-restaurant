import { useEffect, useState } from "react"
import { useParams, Link } from "react-router-dom"
import { fetchRestaurant, fetchMenuItems, createOrder, uploadPhoto } from "../api"
import type { Restaurant, MenuItem } from "../types"
import keycloak from "../keycloak"

// Page détail d'un restaurant — affiche le menu et permet de commander
function RestaurantDetail() {
    // useParams extrait l'id depuis l'URL : /restaurants/3 → id = "3"
    const { id } = useParams<{ id: string }>()
    const isRestaurateur = keycloak.tokenParsed?.realm_access?.roles?.includes("restaurateur") ?? false
    const [restaurant, setRestaurant] = useState<Restaurant | null>(null)
    const [menuItems, setMenuItems] = useState<MenuItem[]>([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)

    // Formulaire de commande
    const [customerName, setCustomerName] = useState("")
    const [orderSuccess, setOrderSuccess] = useState<string | null>(null)
    const [orderError, setOrderError] = useState<string | null>(null)

    useEffect(() => {
        const restaurantId = Number(id)
        // Charge le restaurant et son menu en parallèle
        Promise.all([
            fetchRestaurant(restaurantId),
            fetchMenuItems(restaurantId),
        ])
            .then(([resto, items]) => {
                setRestaurant(resto)
                setMenuItems(items)
            })
            .catch(err => setError(err.message))
            .finally(() => setLoading(false))
    }, [id])

    // Calcule le total du menu (simplifié : on commande tout le menu)
    const total = menuItems.reduce((sum, item) => sum + item.price, 0)

    async function handleOrder() {
        setOrderError(null)
        if (!customerName.trim()) {
            setOrderError("Veuillez entrer votre nom.")
            return
        }
        try {
            const order = await createOrder(Number(id), customerName, total)
            setOrderSuccess(
                `Commande #${order.id} créée ! Statut : ${order.status}`
            )
            setCustomerName("")
        } catch (err) {
            setError(err instanceof Error ? err.message : "Erreur inconnue")
        }
    }

    if (loading) return <p>Chargement...</p>
    if (error) return <p className="error">Erreur : {error}</p>
    if (!restaurant) return <p>Restaurant non trouvé.</p>

    return (
        <div>
            <Link to="/">← Retour aux restaurants</Link>
            <h1>{restaurant.name}</h1>
            <p className="subtitle">{restaurant.address}</p>

            <h2>Menu</h2>
            {menuItems.length === 0 ? (
                <p>Aucun article dans le menu.</p>
            ) : (
                <ul style={{ listStyle: "none", padding: 0 }}>
                    {menuItems.map(item => (
                        <li key={item.id} className="menu-item">
                            <span>{item.name}</span>
                            <strong>{item.price.toFixed(2)} €</strong>
                            {item.image_key && (
                                <img
                                    src={`/api/images/${item.image_key}`}
                                    alt={item.name}
                                    className="menu-item-photo"
                                />
                            )}
                            {isRestaurateur && (
                                <input
                                    type="file"
                                    accept="image/*"
                                    className="upload-input"
                                    onChange={async (e) => {
                                        const file = e.target.files?.[0];
                                        if (!file) return;
                                        await uploadPhoto(item.id, file);
                                        const items = await fetchMenuItems(Number(id));
                                        setMenuItems(items);
                                    }}
                                />
                            )}
                        </li>
                    ))}
                </ul>
            )}

            {/* Formulaire de commande — affiché uniquement s'il y a des articles */}
            {menuItems.length > 0 && (
                <div className="order-form">
                    <h3>Commander (total : {total.toFixed(2)} €)</h3>
                    <div className="form-row">
                        <input
                            type="text"
                            placeholder="Votre nom"
                            value={customerName}
                            onChange={e => setCustomerName(e.target.value)}
                        />
                        <button onClick={handleOrder}>
                            Commander
                        </button>
                    </div>
                    {orderSuccess && <p className="success">{orderSuccess}</p>}
                    {orderError && <p className="error">{orderError}</p>}
                </div>
            )}
        </div>
    )
}

export default RestaurantDetail
