# Remaining work (checked 2026-12-29 against `main`, after PRs #17 to #20)

Each line was checked in the code, in CI, or by running it. "Needs CSS" means software cannot decide it.

## Finished and proven
| Area | Evidence |
|---|---|
| Structure, access scoping, calendar, shifts, capacity, plans, runs, reconciliation | Test suite (241 + 157 tests) and CI on every merge |
| Approval rules, requests, reasons, maker-checker, delegation, escalation, ToDo | New end-to-end journey tests with real users (`test_approval_journey.py`) |
| Frozen plan snapshots (SHA-256) | Verified on the practice plan; tamper test |
| Fresh install and upgrade from an earlier release | Run by CI on every push (`.github/workflows/tests.yml`) |
| Tour (11 user / 20 admin steps), guides, Help assistant, sign-in pages | Browser-checked; guide-in-sync test |
| Backup and restore scripts | Run again on 2026-12-29 with the current code: backup taken, restored into a throw-away site, dropped |
| Management Dashboard (headline numbers vs previous period, trends, units side by side, needs-attention list) | 8 tests; browser-checked; reads only what the user may read |
| Printed forms: plan, run, reconciliation (A4, DRAFT stamp, sign-off boxes) | Rendered from real practice records in tests; plan sheet fits one page |
| Organization history: every structural change recorded with a fingerprint; tree viewable as of a past date | 7 tests including tamper detection and access |

## Things to know about how approvals behave
* A person holding only the CSS approver role cannot be picked on a company-wide rule: they also need ordinary ERPNext access to the company. (Tested, documented in the guide.)
* Once a Production Plan rule is active, the practice-run builder stops with a clear message. Build the practice run first.
* A plan approved before snapshots existed must be cancelled and amended before new runs.

## Not done
| # | Item | Who | Notes |
|---|---|---|---|
| 1 | Real approval policy: who approves plans, specifications, tolerances; escalation roles and hours; who may delegate | Needs CSS | Engine ready; no rule is preconfigured |
| 2 | Real data: units, warehouse owners, products, recipes, machine capacities, quality limits, named users | Needs CSS | Everything now loaded is labelled STARTER |
| 3 | Staging/production server and rehearsal of install, upgrade, backup and restore there | Needs a server | `deploy/STAGING.md` has the steps |
| 4 | Live RMS attendance link: schedule the feed on the RMS host, read-only, never staged against live RMS | Needs RMS host access | Script tested only on made-up rows |
| 5 | KPI definitions for the dashboard signed off by CSS (the working definitions show on hover) | Needs CSS | Change them in `dashboard_kpi.py` if CSS wants different ones |
| 6 | Effective-dated history for configuration other than the organization tree and plans (rates, limits, specifications) | Build, after CSS decides what needs it | Today these change by cancel and amend |
| 7 | Real contact email | Needs CSS | Placeholder in `hooks.py` |
| 8 | Branch protection on `main` (require the check and a review) | Repository owner | Currently none |
| 9 | Acceptance with real users on real stock before any live factory use | Needs CSS | Not claimed anywhere |
