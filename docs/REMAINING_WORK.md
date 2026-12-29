# Remaining work (checked 2026-12-29 against `main`)

Each line was checked in the code, in CI, or by running it. "Needs CSS" means software cannot decide it.

## Finished and proven
| Area | Evidence |
|---|---|
| Structure, access scoping, calendar, shifts, capacity, plans, runs, reconciliation | Test suite (241 + 139 tests) and CI on every merge |
| Approval rules, requests, reasons, maker-checker, delegation, escalation, ToDo | New end-to-end journey tests with real users (`test_approval_journey.py`) |
| Frozen plan snapshots (SHA-256) | Verified on the practice plan; tamper test |
| Fresh install and upgrade from an earlier release | Run by CI on every push (`.github/workflows/tests.yml`) |
| Tour (11 user / 20 admin steps), guides, Help assistant, sign-in pages | Browser-checked; guide-in-sync test |
| Backup and restore scripts | Run once on the test site |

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
| 5 | Group-wide management dashboard with trends, comparisons and drill-downs | Build, after KPI sign-off | Today: 6 reports and 3 home-page number cards, no charts |
| 6 | Effective-dated revisions for other configuration and for the organisation tree | Build, after CSS decides what needs history | Today: cancel and amend; unit changes need a recorded reason and an impact preview |
| 7 | Printed-form layouts (plan, run, reconciliation) | Build, after CSS supplies layouts | None exist |
| 8 | Real contact email | Needs CSS | Placeholder in `hooks.py` |
| 9 | Branch protection on `main` (require the check and a review) | Repository owner | Currently none |
| 10 | Acceptance with real users on real stock before any live factory use | Needs CSS | Not claimed anywhere |
