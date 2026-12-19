import { BrowserRouter, Routes, Route, Link } from "react-router-dom"
import RestaurantList from "./pages/RestaurantList"
import RestaurantDetail from "./pages/RestaurantDetail"
import OrderList from "./pages/OrderList"
import keycloak from "./keycloak"

// App = le routeur principal, aiguille vers la bonne page selon l'URL
function App() {
    // Nom affiché : celui du token Keycloak, ou "Utilisateur" par défaut
    const username = keycloak.tokenParsed?.preferred_username ?? "Utilisateur"

    // Déconnexion : Keycloak ferme la session et redirige vers sa page de login
    const handleLogout = () => {
    keycloak.logout({ redirectUri: "https://resto.local/" })
    }

    return (
        <BrowserRouter>
            <div className="container">
                {/* Barre de navigation — présente sur toutes les pages */}
                <nav className="nav">
                    <div className="nav-links">
                        <Link to="/">Restaurants</Link>
                        <Link to="/orders">Mes commandes</Link>
                    </div>
                    <div className="nav-user">
                        <span>{username}</span>
                        <button onClick={handleLogout} className="btn-logout">
                            Déconnexion
                        </button>
                    </div>
                </nav>

                {/* Aiguillage URL → composant */}
                <Routes>
                    <Route path="/" element={<RestaurantList />} />
                    <Route path="/restaurants/:id" element={<RestaurantDetail />} />
                    <Route path="/orders" element={<OrderList />} />
                    <Route path="*" element={<p>Page non trouvée.</p>} />
                </Routes>
            </div>
        </BrowserRouter>
    )
}

export default App