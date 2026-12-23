# Staging server (suggested: 8 GB RAM, 4 vCPU, Ubuntu 24.04)

1. Install MariaDB 10.11, Redis, Node 24, Python 3.14, wkhtmltopdf, then `pip install frappe-bench`.
2. As a non-root user: `bench init --frappe-branch version-16-hotfix frappe-bench`, then get `payments`, `erpnext`
   (both `version-16-hotfix`) and this app. `bench new-site <name> --install-app erpnext`, then `install-app css_group_core`.
3. Staging only: `bench --site <name> set-config allow_tests true` and create a Company named "CSS Group"
   before `bench --site <name> run-tests --app css_group_core`. Never enable `allow_tests` on the live site.
4. `bench setup production <user>` for supervisor and nginx; add HTTPS with `bench setup lets-encrypt`.
5. Schedule `deploy/backup.sh` nightly and run `deploy/restore_test.sh` after the first backup and monthly.
6. Deploy order: push to a branch, CI must pass, then `bench update` on staging, check by hand, then production.
   The CSS-RMS site has no staging; do not point staging at the live RMS database.
