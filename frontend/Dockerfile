# Stage 1 — Build
FROM node:20-alpine AS build

WORKDIR /app

# Copier les fichiers de dépendances d'abord (cache Docker)
COPY package.json package-lock.json ./

# Installer les dépendances
RUN npm ci

# Copier le code source
COPY . .

# Builder l'application
RUN npm run build

# Stage 2 — Serveur de production
FROM nginx:alpine

# Config Nginx pour SPA (React Router)
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copier le build depuis le stage précédent
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]