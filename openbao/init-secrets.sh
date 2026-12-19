#!/bin/sh
# Attend qu'OpenBao soit prêt
until curl -sf http://openbao:8200/v1/sys/health > /dev/null 2>&1; do
    echo "En attente d'OpenBao..."
    sleep 2
done

echo "OpenBao prêt, injection des secrets..."

# Base de données
curl -s -X POST http://openbao:8200/v1/secret/data/resto/database \
  -H "X-Vault-Token: dev-root-token" \
  -H "Content-Type: application/json" \
  -d '{"data": {"username": "resto_app", "password": "resto_dev_2026"}}'

# Keycloak
curl -s -X POST http://openbao:8200/v1/secret/data/resto/keycloak \
  -H "X-Vault-Token: dev-root-token" \
  -H "Content-Type: application/json" \
  -d '{"data": {"admin_password": "admin"}}'

# RabbitMQ
curl -s -X POST http://openbao:8200/v1/secret/data/resto/rabbitmq \
  -H "X-Vault-Token: dev-root-token" \
  -H "Content-Type: application/json" \
  -d '{"data": {"username": "guest", "password": "guest"}}'

echo "Secrets injectés avec succès."
