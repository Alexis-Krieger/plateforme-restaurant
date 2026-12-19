// Point d'entrée — initialise Keycloak AVANT de monter React
// Si l'utilisateur n'est pas connecté, Keycloak le redirige vers la page de login
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import keycloak from "./keycloak.ts";
import "./index.css";

keycloak
    .init({
        onLoad: "login-required",       // Redirige vers Keycloak si pas connecté
        checkLoginIframe: false,        // Désactive le check iframe (simplifie le dev)
    })
    .then(() => {
        // Rafraîchit le token 30 secondes avant son expiration
        setInterval(() => {
            keycloak.updateToken(30)  // 30 = refresh si expire dans < 30s
                .catch(() => keycloak.login());  // si le refresh échoue → re-login
        }, 10000);  // vérifie toutes les 10 secondes
        createRoot(document.getElementById("root")!).render(
            <StrictMode>
                <App />
            </StrictMode>
        );
    })
    .catch((err) => {
        console.error("Échec de l'initialisation Keycloak", err);
    });