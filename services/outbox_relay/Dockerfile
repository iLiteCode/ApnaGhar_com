# syntax=docker/dockerfile:1
# Outbox relay + event consumers: tiny image (no Django, no backend source). Build context = services/ (see compose.microservices.yaml).
FROM python:3.10-slim-bookworm
RUN pip install --no-cache-dir kafka-python==2.0.2 pymongo==3.11.4 \
 && useradd --system --uid 10001 --home /app app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY outbox_relay/relay.py outbox_relay/relay_health.py /app/
COPY consumers/ /app/consumers/
USER app
CMD ["python", "relay.py"]
