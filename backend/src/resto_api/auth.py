"""Vérification des tokens JWT émis par Keycloak.

Principe : l'API récupère la clé publique de Keycloak (une seule fois),
puis vérifie chaque token localement — sans rappeler Keycloak à chaque requête.
C'est le même principe qu'un certificat : on fait confiance à l'émetteur via sa clé publique.
"""

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2AuthorizationCodeBearer
from jose import JWTError, jwt

from resto_api.config import settings

# Schéma OAuth2 — indique à FastAPI (et à Swagger) où se connecter
oauth2_scheme = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{settings.keycloak_url}/protocol/openid-connect/auth",
    tokenUrl=f"{settings.keycloak_url}/protocol/openid-connect/token",
)

# Cache des clés publiques — récupérées une seule fois au démarrage
_jwks_cache: dict | None = None


def _get_jwks() -> dict:
    """Récupère les clés publiques de Keycloak (endpoint standard OIDC).

    Le cache évite d'appeler Keycloak à chaque requête.
    En intégration, c'est l'équivalent du référentiel de certificats partenaires.
    """
    global _jwks_cache
    if _jwks_cache is None:
        url = f"{settings.keycloak_url}/protocol/openid-connect/certs"
        response = httpx.get(url)
        response.raise_for_status()
        _jwks_cache = response.json()
    return _jwks_cache


def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    """Dépendance FastAPI : extrait et vérifie l'utilisateur depuis le JWT.

    Utilisé avec Depends(get_current_user) sur les endpoints protégés.
    Renvoie le payload décodé (sub, roles, email, etc.).
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token invalide ou expiré",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        jwks = _get_jwks()
        payload = jwt.decode(
            token,
            jwks,
            algorithms=["RS256"],
            audience="account",
            options={"verify_aud": True},
        )
        if payload.get("sub") is None:
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception


def require_role(role: str):
    """Fabrique une dépendance qui exige un rôle spécifique.

    Exemple : Depends(require_role("restaurateur"))
    Vérifie d'abord le token (via get_current_user), puis le rôle dans realm_access.
    """
    def role_checker(user: dict = Depends(get_current_user)) -> dict:
        roles = user.get("realm_access", {}).get("roles", [])
        if role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Rôle '{role}' requis",
            )
        return user
    return role_checker
