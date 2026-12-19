import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { fetchRestaurants, searchRestaurants } from "../api";
import type { Restaurant } from "../types"

function RestaurantList() {
    const [restaurants, setRestaurants] = useState<Restaurant[]>([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState<string | null>(null)
    const [query, setQuery] = useState("")
    const [results, setResults] = useState<any[] | null>(null)

    useEffect(() => {
        fetchRestaurants()
            .then(data => setRestaurants(data))
            .catch(err => setError(err.message))
            .finally(() => setLoading(false))
    }, [])

    async function handleSearch(e: React.FormEvent) {
        e.preventDefault()
        if (query.trim() === "") {
            setResults(null)
            return
        }
        const data = await searchRestaurants(query)
        setResults(data)
    }

    if (loading) return <p>Chargement...</p>
    if (error) return <p className="error">Erreur : {error}</p>

    const displayList = results || restaurants

    return (
        <div>
            <h1>🍽️ Restaurants</h1>

            <form onSubmit={handleSearch} className="search-form">
                <input
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Rechercher un restaurant ou un plat..."
                />
                <button type="submit">Rechercher</button>
                {results !== null && (
                    <button type="button" onClick={() => { setQuery(""); setResults(null); }}>
                        Effacer
                    </button>
                )}
            </form>

            {displayList.length === 0 ? (
                <p>Aucun résultat.</p>
            ) : (
                <ul style={{ listStyle: "none", padding: 0 }}>
                    {displayList.map((r: any) => (
                        <li key={r.id} className="card">
                            <Link to={`/restaurants/${r.id}`}>
                                <h2>{r.name}</h2>
                                <p className="subtitle">{r.address}</p>
                                {r.score && <p className="subtitle">Pertinence : {r.score.toFixed(2)}</p>}
                            </Link>
                        </li>
                    ))}
                </ul>
            )}
        </div>
    )
}

export default RestaurantList