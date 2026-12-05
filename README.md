# BNA — Banque Nationale d'Algérie (Démo pédagogique)

Portail client + espace banque (Agent / Admin) relié à PostgreSQL via **FastAPI**.

## Structure

```
bna-bank/
├── frontend/          # HTML + CSS + JS
│   ├── index.html
│   ├── connexion.html
│   ├── client.html
│   ├── admin.html
│   ├── css/style.css
│   └── js/
│       ├── anim.js      # thème, animations, toast
│       ├── store.js     # client API + auth JWT
│       ├── home.js      # page connexion
│       ├── client.js    # espace client
│       └── admin.js     # espace agent/admin
└── backend/
    ├── schema.sql                 # schéma complet bank
    ├── BankServices_DevSeed.sql   # données de démo
    ├── requirements.txt
    └── app/
        ├── main.py
        ├── core/   (config, db, security, deps)
        ├── models/
        ├── schemas/
        └── routers/ (auth, client, admin)
```

## Prérequis

- Python 3.11+
- PostgreSQL 15+
- Node non requis (front pur)

## Base de données

```bash
# Créer la base et un rôle
sudo -u postgres psql -c "CREATE USER bank WITH PASSWORD 'bank';"
sudo -u postgres psql -c "CREATE DATABASE bankservices OWNER bank;"
sudo -u postgres psql -c "GRANT ALL ON DATABASE bankservices TO bank;"

# Charger le schéma (rôle avec droit CREATE EXTENSION)
psql -U postgres -d bankservices -f backend/schema.sql

# Données de démo
psql -U bank -d bankservices -f backend/BankServices_DevSeed.sql
```

> Le démarrage de FastAPI crée aussi les tables `bank.account_requests` et `bank.system_parameters` si absentes.

## Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Variables optionnelles (sinon valeurs par défaut dans config.py)
export DATABASE_URL="postgresql+asyncpg://bank:bank@localhost:5432/bankservices"
export JWT_SECRET="change-me-in-production"
export AGENT_CODE="AGENT-2026"
export ADMIN_CODE="ADMIN-2026"

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API docs : http://127.0.0.1:8000/docs  
- Health  : http://127.0.0.1:8000/api/health  
- Front servi aussi par FastAPI sur http://127.0.0.1:8000/

## Comptes de démo

| Espace   | E-mail                     | Mot de passe    | Code secret   |
|----------|----------------------------|-----------------|---------------|
| Client   | client1@bankservices.test  | ChangeMe!2026   | (PIN détresse optionnel : Duress#1357) |
| Client   | client2@bankservices.test  | ChangeMe!2026   | —             |
| Agent    | agent1@bankservices.test   | ChangeMe!2026   | AGENT-2026    |
| Admin    | admin@bankservices.test    | ChangeMe!2026   | ADMIN-2026    |

## Fonctionnalités branchées

**Client**
- Tableau de bord, comptes multi-devises, virements, dépôt, retrait
- Relevés imprimables, profil, code de détresse, changement de mot de passe
- Journal de sécurité personnel

**Agent / Admin**
- KPI agence, clients, comptes (geler / réactiver)
- Opérations guichet (versement, retrait, virement, chèque, agios)
- Ouverture de compte, demandes d'ouverture (approbation admin)
- Journal sécurité + alertes détresse
- Analyse flux, gestion du personnel (admin)
- Codes secrets agent/admin, export JSON

## Notes techniques

- Auth JWT Bearer, rôles séparés (CLIENT / AGENT / ADMIN)
- Mots de passe Argon2id (compatibles avec le seed)
- Les opérations client/agent mettent à jour `account_balances` (mode démo simplifié ; le schéma complet utilise le grand livre à double entrée)
- CORS ouvert en dev ; restreindre `CORS_ORIGINS` en production
- Thème clair/sombre et masquage des soldes côté front (localStorage)

## Développement front seul

Si l'API tourne ailleurs, dans chaque page HTML avant les scripts :

```html
<script>window.BNA_API_BASE = "http://localhost:8000/api";</script>
```

Par défaut `store.js` pointe vers `http://127.0.0.1:8000/api`.
