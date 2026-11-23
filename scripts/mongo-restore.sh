#!/usr/bin/env bash
# Restore a backup archive into the CONTAINERISED MongoDB (compose profile "mongo").
# Refuses to touch the host MongoDB and refuses to overwrite a non-empty target database unless DROP=1.
#   docker compose --profile mongo up -d mongodb
#   scripts/mongo-restore.sh backups/mongo/<file>.archive.gz
#   DROP=1 scripts/mongo-restore.sh <file>     # replace the existing contents of the container's database
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."

ARCHIVE="${1:?usage: scripts/mongo-restore.sh <archive.gz>}"
[ -f "$ARCHIVE" ] || { echo "No such file: $ARCHIVE" >&2; exit 1; }
MONGO_DB="${MONGO_DB:-ApnaGhar}"
CONTAINER="$(docker compose --profile mongo ps -q mongodb)"
[ -n "$CONTAINER" ] || { echo "mongodb container is not running (docker compose --profile mongo up -d mongodb)" >&2; exit 1; }

EXISTING="$(docker exec "$CONTAINER" mongosh --quiet "$MONGO_DB" --eval 'db.getCollectionNames().length' | tail -1)"
if [ "$EXISTING" != "0" ] && [ "${DROP:-0}" != "1" ]; then
  echo "Target database '$MONGO_DB' already has $EXISTING collections. Re-run with DROP=1 to replace them." >&2
  exit 1
fi

DROP_FLAG=""
[ "${DROP:-0}" = "1" ] && DROP_FLAG="--drop"

docker exec -i "$CONTAINER" mongorestore --archive --gzip $DROP_FLAG --nsInclude="$MONGO_DB.*" < "$ARCHIVE"
echo "Restored. Collections now: $(docker exec "$CONTAINER" mongosh --quiet "$MONGO_DB" --eval 'db.getCollectionNames().length' | tail -1)"
