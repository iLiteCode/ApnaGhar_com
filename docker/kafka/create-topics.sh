#!/bin/sh
# Idempotent topic bootstrap (kafka-topics --if-not-exists). Run by the one-shot "kafka-init" service.
# Event topics: 3 partitions, 7-day retention. Dead-letter topics: 1 partition, 30-day retention.
# Phase 13: the topics of the microservice event design (docs/MICROSERVICES_PLAN_PHASE1-3.md section 6). The earlier dotted topic names stay so nothing
# that already refers to them breaks; no data was ever published to them.
set -eu

BOOTSTRAP="${KAFKA_BOOTSTRAP_SERVERS:-kafka:9092}"
KT=/opt/kafka/bin/kafka-topics.sh
EVENT_TOPICS="user-events property-events offer-events appointment-events payment-events subscription-events notification-events search-events admin-events user.created property.created property.updated property.approved property.deleted subscription.created subscription.expired notification.requested"

for t in $EVENT_TOPICS; do
  $KT --bootstrap-server "$BOOTSTRAP" --create --if-not-exists --topic "$t" \
      --partitions 3 --replication-factor 1 --config retention.ms=604800000
  $KT --bootstrap-server "$BOOTSTRAP" --create --if-not-exists --topic "$t.dlq" \
      --partitions 1 --replication-factor 1 --config retention.ms=2592000000
done

echo "Topics ready:"
$KT --bootstrap-server "$BOOTSTRAP" --list
