FROM python:3.11-slim

WORKDIR /app

# Installer uv (gestionnaire de paquets Python)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copier les fichiers de dépendances d'abord (cache Docker)
COPY pyproject.toml uv.lock ./

# Installer les dépendances SANS le projet (le code n'est pas encore là)
RUN uv sync --frozen --no-dev --no-install-project

# Copier le code source
COPY src/ src/
COPY alembic/ alembic/
COPY alembic.ini .

# Installer le projet lui-même (maintenant que le code est là)
RUN uv sync --frozen --no-dev

# Port exposé par l'API
EXPOSE 8000

# Commande de démarrage
CMD ["uv", "run", "resto-api"]