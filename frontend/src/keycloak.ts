// Configuration du client Keycloak — point d'entrée unique pour l'authentification
// Même principe que api.ts : un seul endroit à modifier si la config change
import Keycloak from "keycloak-js";

const keycloak = new Keycloak({
    url: "/auth",       // Serveur Keycloak
    realm: "resto",                     // Notre realm
    clientId: "resto-frontend",         // Le client déclaré dans Keycloak (étape 3.2)
});

export default keycloak;
