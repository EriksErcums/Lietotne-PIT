#!/bin/sh
# DB dublēšana (PPS 3.2.4., PPA 2.3.5.). Izpilda SAIMNIEKDATORA cron:
#   0 3 * * *  /ceļš/uz/lietotne/uzdevumi/dublesana.sh >> /var/log/lietotne-dublesana.log 2>&1
# Glabā dublējumus 14 dienas (B4 bibliotēka, PKV 3. tabula).
set -eu

PROJEKTS="$(cd "$(dirname "$0")/.." && pwd)"
MERKIS="${DUBLESANAS_DIREKTORIJA:-/var/backups/lietotne}"
LAIKS="$(date +%Y-%m-%d_%H%M)"

mkdir -p "$MERKIS"
cd "$PROJEKTS"

# Root parole tiek nolasīta konteinerā no tā vides, nevis komandrindā
docker compose exec -T db sh -c \
  'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --routines --no-tablespaces "$MYSQL_DATABASE"' \
  | gzip > "$MERKIS/lietotne_$LAIKS.sql.gz"

find "$MERKIS" -name 'lietotne_*.sql.gz' -mtime +14 -delete
echo "$(date -Is) dublējums izveidots: $MERKIS/lietotne_$LAIKS.sql.gz"
