# ApnaGhar_Main

ApnaGhar real-estate platform: a customer website, an admin panel and a Django REST backend on MongoDB, run with Docker Compose behind Nginx.

## Layout

| Folder | What it is |
|---|---|
| `ApnaGhar-Customer/` | Customer website (React) |
| `admin/` | Admin panel (React, served under `/admin`) |
| `ApnaGhar-Customer-Backend/` | Django + djongo REST API (MongoDB) |
| `docker/` | Dockerfiles, Nginx config, MongoDB/Kafka helpers |
| `compose.yaml`, `compose.prebuilt.yaml` | Docker Compose stack (two backend replicas behind Nginx, Redis cache) |
| `docs/` | Architecture map and infrastructure notes |
| `scripts/` | MongoDB backup / restore helpers |

## Run

```bash
cp .env.example .env        # then fill in your own values (never commit .env)
docker compose up -d --build
```

Ports are set in `compose.yaml` / `.env.example` (API on `8000`; the customer site and the admin panel under `/admin/` are served through Nginx).
The backend can run two replicas: `docker compose up -d --scale backend=2`.

## Secrets and configuration (important)

This repository contains **no real credentials**. Values you must provide yourself:

- **`.env`** (copy from `.env.example`): Django secret key, MongoDB connection, optional Google Maps key, etc.
- **`CONFIG_ENCRYPTION_KEY`**: a Fernet key used to encrypt API credentials stored from the admin panel. Generate one with
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep it out of the database and out of git.
- **Firebase service-account JSON** (push notifications): place `houzza-customer-app-firebase-adminsdk-*.json` next to `manage.py`; it is git-ignored.
- **Razorpay, Mobile OTP (MSG91) and AI (OpenAI/Anthropic) keys** are entered in the admin panel under *Settings* and stored encrypted; no key needs to be edited in source.
- Placeholders such as `YOUR_GOOGLE_MAPS_API_KEY` and `YOUR_OPENAI_API_KEY` in the frontend code must be replaced with your own values before building.

If you ever committed a real key, rotate it at the provider.
