# Infrastructure reference (MongoDB, Redis, Kafka)

## MongoDB

**Driver stack:** Django 3.1 + **djongo 1.3.7** + **pymongo 3.11.4** (SQL-to-Mongo translation, not MongoEngine).
Verified: pymongo 3.11.4 connects to and queries MongoDB 7.0 (the version of the existing local database).

### Connection (env-driven via `docker/backend/docker_settings.py`)
| Variable | Default | Meaning |
|---|---|---|
| `MONGO_URI` | `mongodb://host.docker.internal:27017/` | Existing Windows MongoDB, no data moved |
| `MONGO_DB` | `ApnaGhar` | Database name |
| `MONGO_ROOT_USER` / `MONGO_ROOT_PASSWORD` | empty | Enables auth on the *containerised* MongoDB only |

Containerised instead of host: `docker compose --profile mongo up -d mongodb`, then set
`MONGO_URI=mongodb://mongodb:27017/` (with credentials + `?authSource=admin` if auth is enabled).
Data lives in the named volumes `apnaghar_mongo_data` / `apnaghar_mongo_config`. The container is not published to the host.

### Backup / restore
```bash
scripts/mongo-backup.sh                      # read-only mongodump of ApnaGhar -> backups/mongo/<stamp>-ApnaGhar.archive.gz
docker compose --profile mongo up -d mongodb
scripts/mongo-restore.sh backups/mongo/<file>.archive.gz     # refuses a non-empty target
DROP=1 scripts/mongo-restore.sh <file>                       # explicit replace of the container's database
```
Restore only ever targets the container. Only the `ApnaGhar` database is dumped; the other databases on your local
server (`jobbot`, `lexcounsel`, `moneytrack`) are not part of this project and are not touched.
`backups/` is git-ignored because dumps contain user data.

### Indexes
`docker/mongo/indexes.js` (31 additive indexes) is **not applied to your live database**. Today the data collections only
have `_id`, and `authtoken_token` has no index on `key`, which every authenticated request looks up. The data is small (299 docs),
so this is about scale, not current speed. Apply it after a backup and after your approval:
`mongosh "mongodb://localhost:27017/ApnaGhar" --file docker/mongo/indexes.js`. Roll back by dropping indexes by name; no documents change.
Field types differ per collection (`property.user_id` is a string, `property_images.property_id` is an ObjectId), so the index
definitions follow each collection's stored type; do not "normalise" them without a data migration.

### Migration strategy (host MongoDB -> container/managed)
1. Back up (above). 2. Restore into the container. 3. Compare per-collection counts (done once: 43 collections / 299 documents identical).
4. Point `MONGO_URI` at the container and smoke-test. 5. Keep the host database untouched as the rollback path.
Production: MongoDB Atlas or a replica set (needed for transactions and the planned outbox pattern); the containerised single node is for dev only.

## Redis
`redis:7-alpine`, AOF persistence on (`redis_data` volume), `maxmemory 256mb`, `allkeys-lru`. Not published to the host.
Verified: PONG, `SET ... EX`, TTL countdown, value survives a restart.
`allkeys-lru` may evict any key, which is right for caches but **wrong for Kafka idempotency records**; those go in MongoDB
(unique index on `event_id`) or a separate Redis with `noeviction`. Key scheme: `ag:<entity>:<kind>:<id>`.

## Kafka
`apache/kafka:3.8.0`, single KRaft node, volume `kafka_data`. Inside Docker use `kafka:9092`; from the host `localhost:29092`.
`kafka-init` (one-shot, idempotent) creates 8 event topics (3 partitions, 7-day retention) and a `<topic>.dlq` for each
(1 partition, 30-day retention). Topics: `user.created`, `property.created|updated|approved|deleted`,
`subscription.created|expired`, `notification.requested`.
Verified: produce, consume with a consumer group (lag 0), data survives a broker restart, re-running init creates nothing twice.
Single node means replication factor 1; production needs 3 brokers (MSK) and replication factor 3.

## Running on a small machine
This host has ~8 GB RAM. Build the React images one at a time, not in parallel:
`docker compose build backend && docker compose build customer-frontend && docker compose build admin-frontend`.
