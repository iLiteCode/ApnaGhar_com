#!/usr/bin/env bash
# Read-only logical backup of ONE database (default: ApnaGhar) to ./backups/mongo/<timestamp>.archive.gz
# Uses the mongodump from the mongo:7.0 image, so no local tools are needed. Never writes to the source database.
#   scripts/mongo-backup.sh                                  # host MongoDB
#   MONGO_URI=mongodb://mongodb:27017 scripts/mongo-backup.sh   # (run with --network apnaghar_apnaghar)
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash on Windows must not rewrite the /backup container path
cd "$(dirname "$0")/.."

MONGO_URI="${MONGO_URI:-mongodb://host.docker.internal:27017}"
MONGO_DB="${MONGO_DB:-ApnaGhar}"
NETWORK_ARG=()
[ -n "${DOCKER_NETWORK:-}" ] && NETWORK_ARG=(--network "$DOCKER_NETWORK")

STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="backups/mongo"
mkdir -p "$OUT_DIR"
FILE="$STAMP-$MONGO_DB.archive.gz"

docker run --rm "${NETWORK_ARG[@]}" --add-host host.docker.internal:host-gateway \
  -v "$(pwd -W 2>/dev/null || pwd)/$OUT_DIR:/backup" \
  mongo:7.0 mongodump --uri "$MONGO_URI" --db "$MONGO_DB" --archive="/backup/$FILE" --gzip

echo "Backup written: $OUT_DIR/$FILE ($(du -h "$OUT_DIR/$FILE" | cut -f1))"
