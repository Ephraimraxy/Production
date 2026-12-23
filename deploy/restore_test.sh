#!/usr/bin/env bash
# Proves the newest backup can be restored: loads it into a throw-away site, counts key records, drops the site.
#   restore_test.sh <bench folder> <site> <mariadb root password>
set -euo pipefail
BENCH="${1:?bench folder}"; SITE="${2:?site name}"; ROOTPW="${3:?mariadb root password}"
SCRATCH="restoretest.localhost"
cd "$BENCH"
SQL=$(ls -1t "sites/$SITE/private/backups/"*-database.sql.gz | head -1)
echo "Restoring $SQL into $SCRATCH"
bench new-site "$SCRATCH" --mariadb-root-password "$ROOTPW" --admin-password restoretest --no-setup-db-install 2>/dev/null || \
bench new-site "$SCRATCH" --mariadb-root-password "$ROOTPW" --admin-password restoretest
bench --site "$SCRATCH" --force restore "$SQL" --mariadb-root-password "$ROOTPW"
for dt in "CSS Manufacturing Run" "CSS Downtime Reason" "CSS Offline Entry"; do
  n=$(bench --site "$SCRATCH" execute frappe.db.count --args "[\"$dt\"]" | tail -1); printf '%s: %s\n' "$dt" "${n:-0}"
done
bench drop-site "$SCRATCH" --force --mariadb-root-password "$ROOTPW"
echo "Restore test finished: the backup is usable."
