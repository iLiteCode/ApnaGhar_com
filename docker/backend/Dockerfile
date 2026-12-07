# syntax=docker/dockerfile:1
# Django backend (Django 3.1 + djongo + DRF). Python 3.10 matches the local venv (3.10.11).
# Build context: ApnaGhar-Customer-Backend/   Extra context "cfg": docker/backend/

FROM python:3.10-slim-bookworm AS builder
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential pkg-config libcairo2-dev libffi-dev \
 && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# requirements.txt in the repo is UTF-16; convert a copy so the original stays untouched.
COPY requirements.txt /tmp/requirements.utf16.txt
RUN iconv -f UTF-16 -t UTF-8 /tmp/requirements.utf16.txt | tr -d '\r' | sed '/^[[:space:]]*$/d' > /tmp/requirements.txt \
 && pip install --no-cache-dir -r /tmp/requirements.txt gunicorn==21.2.0


FROM python:3.10-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends libcairo2 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --home /app app

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=docker_settings

WORKDIR /app
COPY . /app
# Env-driven settings overlay; imports the project's Admin.settings unchanged.
COPY --from=cfg docker_settings.py /app/docker_settings.py
RUN mkdir -p /app/media && chown -R app:app /app/media

USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/admin/login/', timeout=4).status==200 else 1)"

CMD ["sh", "-c", "exec gunicorn Admin.wsgi:application --bind 0.0.0.0:8000 --workers ${GUNICORN_WORKERS:-3} --worker-class gthread --threads ${GUNICORN_THREADS:-8} --timeout ${GUNICORN_TIMEOUT:-60} --access-logfile - --error-logfile -"]
