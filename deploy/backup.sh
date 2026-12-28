#!/usr/bin/env sh
# Daily PostgreSQL backup for the production stack. Keeps 14 days.
# Usage (from anywhere): ./deploy/backup.sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p backups
FILE="backups/ecommerce_$(date +%F_%H%M).sql.gz"
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$FILE"
find backups -name 'ecommerce_*.sql.gz' -mtime +14 -delete
echo "Backup written: $FILE"
