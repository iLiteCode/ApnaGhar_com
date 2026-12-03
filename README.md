# ApnaGhar

Real-estate platform for buying, renting and listing property: a customer website, an admin panel and a Django REST backend on
MongoDB, run with Docker Compose behind Nginx.

## Applications

| Application | Folder | Technology | Local URL (Docker) |
|---|---|---|---|
| Customer website | `ApnaGhar-Customer/` | React 18, react-scripts, Tailwind CSS, React Router 5 | http://localhost:4000 |
| Admin panel | `admin/` | React 18, react-scripts, Tailwind CSS (served under `/admin`) | http://localhost:3000/admin/ |
| Backend API | `ApnaGhar-Customer-Backend/` | Python 3.10, Django 3.1, Django REST Framework, djongo / pymongo | http://localhost:8000 |

## Architecture

Nginx (`docker/nginx/nginx.conf`) is the only published entry point. It serves both frontends and routes API paths either to the
Django monolith (`backend`) or, with the `ms` Compose profile, to per-domain services built from the same Django code:
auth-user, property, search, project, offers, billing, appointments, leads, notification, media, analytics and admin-ops
(`services/`). Supporting containers: Redis (optional cache), Kafka with an outbox relay and consumers, and a monitor.
MongoDB is by default the one installed on the host; a containerised MongoDB is available through the `mongo` profile.

```
ApnaGhar-Customer/             customer website
admin/                         admin panel
ApnaGhar-Customer-Backend/     Django project (Admin/ settings, Api/ legacy admin API, RealEstateApp_Api/ customer and admin APIs)
services/                      microservice entry points, shared library and tests
docker/                        Dockerfiles, Nginx, MongoDB and Kafka configuration
compose.yaml                   base stack (frontends, backend, Redis, Nginx)
compose.microservices.yaml     overlay: microservices, Kafka (profile "ms")
compose.prebuilt.yaml          overlay: serve frontends built on the host (low-memory machines)
docs/                          architecture, infrastructure and route-to-service map
scripts/                       MongoDB backup / restore
tests/                         gateway and service contract checks (run against a running stack)
```

## Main features

- Home page search for Buy, Rent, PG, Plots / Land, Commercial and New Projects, with city and locality suggestions and shareable result URLs
- Property and project listings, comparison, saved properties and searches, contact-number views limited by subscription
- Registration and login with mobile OTP or e-mail (verification code, password, mandatory mobile number)
- Subscription plans with Razorpay checkout, offers and coupons, virtual tour booking, feedback and in-app notifications
- Download App page with launch sign-ups
- English, Marathi and Hindi interface; light and dark themes
- Admin panel: dashboard, property / project / amenity management, users and admin accounts, virtual tours, feedback,
  subscription plans, offers, notifications, general / e-mail / OTP / Razorpay / AI / pricing settings and legal pages

## Prerequisites

- Docker Desktop (with Compose v2)
- MongoDB running on the host (default `mongodb://host.docker.internal:27017/`, database `ApnaGhar`), or the `mongo` profile
- For running without Docker: Node.js 22 and npm, Python 3.10
- Plan for memory: the full microservices stack is heavy; 8 GB of RAM is tight

## Configuration

```bash
cp .env.example .env          # then fill in your own values; .env is git-ignored
```

| Variable | Purpose |
|---|---|
| `PUBLIC_API_URL` | API address compiled into both frontends |
| `CUSTOMER_PORT`, `ADMIN_PORT`, `API_PORT` | published ports (4000, 3000, 8000) |
| `DJANGO_SECRET_KEY` | **required**: a long random string (`python -c "import secrets; print(secrets.token_urlsafe(64))"`) |
| `MONGO_URI`, `MONGO_DB` | MongoDB connection |
| `CONFIG_ENCRYPTION_KEY` | Fernet key that encrypts provider credentials saved from the admin panel (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | optional; can instead be set in the admin panel |
| `AUTH_EMAIL_*` | SMTP used for verification and password e-mails until e-mail is configured in the admin panel |
| `MSG91_AUTH_KEY` | optional SMS fallback; the admin panel's OTP settings take precedence |
| `REACT_APP_GOOGLE_MAPS_API_KEY` | browser Maps key (visible to visitors: restrict it by HTTP referrer) |

Microservices additionally use the variables in `.env.microservices.example`. To start the microservices layout used in development, add:

```
COMPOSE_PATH_SEPARATOR=;
COMPOSE_FILE=compose.yaml;compose.microservices.yaml;compose.prebuilt.yaml
COMPOSE_PROFILES=ms
```

Firebase push notifications need a service-account file `houzza-customer-app-firebase-adminsdk-*.json` in
`ApnaGhar-Customer-Backend/` (or set `FIREBASE_CREDENTIALS_FILE`). It is git-ignored and must never be committed.

## Run with Docker

Simple stack (single backend):

```bash
docker compose -f compose.yaml up -d --build
```

With frontends built on the host (recommended on low-memory machines):

```bash
cd ApnaGhar-Customer && npm ci
REACT_APP_API_URL=http://localhost:8000 BUILD_PATH=../docker/customer/prebuilt npm run build
cd ../admin && npm ci
REACT_APP_API_BASE_URL=http://localhost:8000 BUILD_PATH=../docker/admin/prebuilt npm run build
cd .. && docker compose up -d --build          # uses COMPOSE_FILE from .env
```

After changing backend code, rebuild every service that serves the changed route (see `docs/api_service_map.csv`), not only `backend`.

## Run without Docker

```bash
# backend
cd ApnaGhar-Customer-Backend
python -m venv venv && venv/Scripts/activate        # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt                     # the file is UTF-16 encoded
python manage.py runserver 8000

# customer website (set REACT_APP_API_URL=http://localhost:8000 in ApnaGhar-Customer/.env)
cd ApnaGhar-Customer && npm install && npm start

# admin panel (set REACT_APP_API_BASE_URL=http://localhost:8000 in admin/.env)
cd admin && npm install && npm start
```

## Payments, e-mail, SMS and AI

- **Razorpay:** Admin > Settings > Razorpay Settings (stored encrypted), or the `RAZORPAY_*` variables.
- **E-mail:** Admin > Settings > Email OTP / SMTP Settings. Use an app password, never an account password.
- **Mobile OTP:** Admin > Settings > Mobile OTP Settings (MSG91).
- **AI descriptions:** Admin > Settings > AI API Key Settings.
- **Mobile app page:** Admin > Settings > General Settings > Mobile Application.

## Development and testing

```bash
cd ApnaGhar-Customer && npm run build && npx eslint src     # same for admin/
docker compose exec backend python manage.py check
python tests/gateway/route_smoke.py                         # needs the running microservices stack
python tests/gateway/frontend_paths_check.py
```

`tests/contract/` compares each microservice with the monolith; copy a test and `harness.py` into the backend container and run them
one at a time. There are no frontend unit tests at present.

## Security

- Never commit `.env`, service-account files, database dumps, uploads or private keys (see `.gitignore`).
- Earlier commits of this repository contain a Django secret key, an MSG91 key and Google API keys. Treat them as exposed:
  rotate them at the provider and restrict browser keys.
- Set `DEBUG=false`, your own `ALLOWED_HOSTS` / CORS origins and a fresh `DJANGO_SECRET_KEY` for any shared deployment.

## Further reading

`docs/ARCHITECTURE_MAP.md`, `docs/INFRASTRUCTURE.md` (MongoDB, Redis, Kafka, backups) and the `docs/MICROSERVICES_*.md` notes.
