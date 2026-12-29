# Maintenance calendar

Fill in the owner column. One named person and one backup person for the server. Nothing here is automatic unless it says so.

| When | Task | Owner | How you know it worked |
|---|---|---|---|
| Daily (automatic) | Nightly backup runs (`deploy/backup.sh`) | | A new encrypted file appears; the backup status shows today's date |
| Daily | Look at the dashboard, flagged runs and pending approvals | Head of Operations | Pending approvals are decided or escalated |
| Daily (automatic) | Hourly attendance pull from RMS, if the link is on | | Attendance Settings shows "Last read from RMS" with a recent time |
| Weekly | Check the disk has room and the server is up | Server owner | Disk under 80 percent used |
| Weekly | Review failed jobs and the error log | Server owner | Nothing unexplained |
| Monthly | Run the restore test (`deploy/restore_test.sh`) on a copy | Server owner | It prints that the backup is usable |
| Monthly | Apply security updates: staging first, check by hand, then live | Server owner | Both sites open, a practice run still works |
| Monthly | Review who has access; remove leavers and old keys | Administrator | User list matches current staff |
| Every 30 days | Replace the RMS integration key (switch the old one off) | RMS owner and Administrator | Test connection says the token works |
| Quarterly | Management reviews approval policy, KPI targets and tolerances | Management | Edits saved; changes are recorded |
| Quarterly | Practise recovery: restore onto a fresh machine | Server owner | A person can follow the steps alone |
| Yearly | Renew domain and certificate if not automatic; review the contact email | Server owner | Site opens with a valid certificate |

Rules: never put passwords or keys in documents or chat; keep the backup key apart from the backups; do not point staging at the live RMS.
