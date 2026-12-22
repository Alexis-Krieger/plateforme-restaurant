# Phase 13 — Secrets et clés (OpenBao)

## Pourquoi cette phase ?

Dans les phases précédentes, les mots de passe sont **en clair** dans `compose.yaml` :

```yaml
POSTGRES_PASSWORD: resto_dev_2026
DATABASE_URL: postgresql+psycopg://resto_app:resto_dev_2026@postgres:5432/resto_db
KEYCLOAK_ADMIN_PASSWORD: admin
```

Problèmes :
- Quiconque lit le fichier voit tous les secrets
- Si le fichier est commité dans Git, les secrets sont dans l'historique **pour toujours**
- Pas d'audit : impossible de savoir qui a lu quel secret, quand
- Pas de rotation : changer un mot de passe = modifier manuellement tous les fichiers

### Analogie intégration

En intégration, c'est comme stocker les mots de passe des partenaires (SFTP, API, base) en dur dans les flux. Le jour où un mot de passe change, il faut retrouver et modifier tous les flux qui l'utilisent. Un **référentiel de credentials** centralise tout : chaque flux demande ses identifiants au démarrage, et on peut les changer sans toucher aux flux.

OpenBao est ce référentiel.

### OpenBao vs Vault

OpenBao est un fork open-source de HashiCorp Vault (Linux Foundation). Même API, mêmes concepts, 100% gratuit. Les compétences sont directement transférables vers Vault.

## Étapes

### 13.1 — Le problème des secrets en clair

**Objectif** : Identifier tous les secrets exposés dans le projet.

**Statut** : ✅ Fait

**Commande** :
```bash
grep -rn "resto_dev_2026" --include="*.yaml" --include="*.py"
```

**Résultat** : 7 fichiers contiennent `resto_dev_2026` en clair (compose.yaml, config.py, conftest.py, k8s/). Autres secrets exposés : `admin/admin` (Keycloak), `guest:guest` (RabbitMQ).

---

### 13.2 — Installer et configurer OpenBao (Docker)

**Objectif** : Lancer OpenBao en mode dev dans Docker Compose.

**Statut** : ✅ Fait

**Commandes** :
```bash
docker compose up -d openbao
curl http://localhost:8200/v1/sys/health
```

**Vérification** : `initialized: true`, `sealed: false`

---

### 13.3 — Stocker les secrets dans OpenBao

**Objectif** : Écrire les secrets du projet dans le coffre-fort via la CLI.

**Statut** : ✅ Fait

**Commandes** :
```bash
# Stocker le mot de passe PostgreSQL
curl -X POST http://localhost:8200/v1/secret/data/resto/database \
  -H "X-Vault-Token: dev-root-token" \
  -H "Content-Type: application/json" \
  -d '{"data": {"username": "resto_app", "password": "resto_dev_2026"}}'

# Stocker le mot de passe Keycloak
curl -X POST http://localhost:8200/v1/secret/data/resto/keycloak \
  -H "X-Vault-Token: dev-root-token" \
  -H "Content-Type: application/json" \
  -d '{"data": {"admin_password": "admin"}}'

# Stocker les identifiants RabbitMQ
curl -X POST http://localhost:8200/v1/secret/data/resto/rabbitmq \
  -H "X-Vault-Token: dev-root-token" \
  -H "Content-Type: application/json" \
  -d '{"data": {"username": "guest", "password": "guest"}}'

# Vérifier la lecture
curl -s http://localhost:8200/v1/secret/data/resto/database \
  -H "X-Vault-Token: dev-root-token" | python -m json.tool
```

---

### 13.4 — L'API lit ses secrets depuis OpenBao

**Objectif** : Modifier l'API pour récupérer ses secrets depuis OpenBao au démarrage.

**Statut** : ✅ Fait

**Ce qu'on a fait** :
- Ajouté `hvac` (client Python Vault/OpenBao) aux dépendances du backend
- Modifié `config.py` : fonction `_read_vault_secret()` qui contacte OpenBao via `BAO_ADDR` et `BAO_TOKEN`
- `_build_settings()` remplace le placeholder par les vrais identifiants lus dans OpenBao
- Mis à jour `compose.yaml` : services `api` et `scheduler` utilisent `placeholder:placeholder` + `BAO_ADDR`/`BAO_TOKEN`
- Créé `openbao/init-secrets.sh` : script d'initialisation automatique des secrets au démarrage
- Ajouté le service `openbao-init` (curlimages/curl) pour exécuter le script

---

### 13.5 — Test de sécurité : les secrets ne sont plus en clair

**Objectif** : Vérifier que les secrets n'apparaissent plus dans les fichiers de config.

**Statut** : ✅ Fait

**Commande** :
```bash
grep -n "resto_dev_2026" compose.yaml
```

**Résultat** : 0 résultat. Le mot de passe PostgreSQL a été déplacé dans un fichier `.env` (gitignored) et référencé via `${POSTGRES_PASSWORD}` dans compose.yaml.

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/config.py` | Ajout `_read_vault_secret()` + `_build_settings()` — lit les secrets depuis OpenBao |
| `openbao/init-secrets.sh` | Script d'initialisation — écrit les secrets dans le coffre-fort au démarrage |
| `compose.yaml` | Services `openbao` + `openbao-init`, remplacement des secrets par des placeholders |
| `.env` | Mots de passe dev externalisés (gitignored) — référencés via `${VARIABLE}` dans compose |

## Erreurs rencontrées

- **`password authentication failed for user "placeholder"`** : l'API démarrait avant que les secrets soient injectés dans OpenBao. Solution : script d'init `openbao/init-secrets.sh` + service `openbao-init` qui s'exécute automatiquement.
- **OpenBao mode dev perd les données** : en mode dev, le stockage est en mémoire uniquement (par conception). Solution : script d'init reproductible à chaque démarrage.
- **Keycloak `KC_DB: dev-mem` instable** : erreurs H2 et perte d'utilisateurs à chaque redémarrage. Solution : supprimé `KC_DB: dev-mem`, ajouté un volume `keycloak_data` pour persister les données.

## Ce que j'ai appris

- Un **coffre-fort de secrets** (Vault/OpenBao) centralise les credentials : un seul endroit à protéger au lieu de N fichiers
- L'application **demande** ses secrets au démarrage au lieu de les avoir en dur — principe du moindre privilège
- En mode dev, le coffre est éphémère ; en production, il est persisté avec chiffrement + clés de déverrouillage partagées
- `pydantic-settings` : les variables d'environnement surchargent les valeurs par défaut du code — c'est le principe 12-Factor (config par l'environnement)
- OpenBao utilise des **chemins virtuels** (`secret/resto/database`) pour organiser les secrets, avec contrôle d'accès par chemin
- `hvac` (Python) est compatible Vault et OpenBao — même API
- Le fichier `.env` (gitignored) + `${VARIABLE}` dans compose.yaml permet de retirer les secrets des services qui ne supportent pas de coffre-fort (PostgreSQL)
