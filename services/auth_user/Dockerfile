# syntax=docker/dockerfile:1
# auth-user service image. Reuses the EXISTING backend source (views/models/serializers) with its own URL config + shared library.
# Build with named contexts (see compose.microservices.yaml):  backend = ApnaGhar-Customer-Backend, cfg = docker/backend, common = services/common
# The dependency layers below are identical to docker/backend/Dockerfile, so Docker reuses the already-built pip layer.
FROM python:3.10-slim-bookworm AS builder
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential pkg-config libcairo2-dev libffi-dev \
 && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY --from=backend requirements.txt /tmp/requirements.utf16.txt
RUN iconv -f UTF-16 -t UTF-8 /tmp/requirements.utf16.txt | tr -d '\r' | sed '/^[[:space:]]*$/d' > /tmp/requirements.txt \
 && pip install --no-cache-dir -r /tmp/requirements.txt gunicorn==21.2.0

FROM python:3.10-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends libcairo2 \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --home /app app
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=auth_user_service.settings \
    PYTHONPATH=/app:/svc/common:/svc
WORKDIR /app
# only the source packages are copied (never the host venv, media or secrets that sit in the backend folder)
COPY --from=backend Admin /app/Admin
COPY --from=backend Api /app/Api
COPY --from=backend RealEstateApp_Api /app/RealEstateApp_Api
COPY --from=backend manage.py /app/manage.py
COPY --from=cfg docker_settings.py /app/docker_settings.py
COPY --from=common apnaghar_common /svc/common/apnaghar_common
COPY auth_user_service /svc/auth_user_service
RUN mkdir -p /app/media && chown -R app:app /app/media
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3).status==200 else 1)"
# one worker with threads keeps the container small; scale by running more containers (replicas), not more workers
CMD ["sh", "-c", "exec gunicorn auth_user_service.wsgi:application --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-1} --worker-class gthread --threads ${GUNICORN_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-60} --graceful-timeout 20 --access-logfile - --error-logfile -"]
