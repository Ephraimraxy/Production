#!/usr/bin/env bash
# Nightly backup of one site, keeping the newest N days. Run as the bench user, e.g. from cron:
#   30 1 * * * /path/to/production/deploy/backup.sh /home/frappe/frappe-bench site.example.com 14
set -euo pipefail
BENCH="${1:?bench folder}"; SITE="${2:?site name}"; KEEP_DAYS="${3:-14}"
cd "$BENCH"
bench --site "$SITE" backup --with-files
find "sites/$SITE/private/backups" -type f -mtime "+$KEEP_DAYS" -delete
echo "Latest backups:"; ls -1t "sites/$SITE/private/backups" | head -4
