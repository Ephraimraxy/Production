# Remaining work (checked 2026-12-31 against `main`, after PRs #17 to #31)

The live version of this list is the **Release Readiness Checklist** inside the app (CSS Administration). Lines the system can test are tested every time; every other line needs an owner and written evidence before it can be marked Passed.

Each line was checked in the code, in CI, or by running it. "Needs CSS" means software cannot decide it.

## Finished and proven
| Area | Evidence |
|---|---|
| Structure, access scoping, calendar, shifts, capacity, plans, runs, reconciliation | Test suite (241 + 233 tests) and CI on every merge |
| Approval rules, requests, reasons, maker-checker, delegation, escalation, ToDo | New end-to-end journey tests with real users (`test_approval_journey.py`) |
| Frozen plan snapshots (SHA-256) | Verified on the practice plan; tamper test |
| Fresh install and upgrade from an earlier release | Run by CI on every push (`.github/workflows/tests.yml`) |
| Tour (11 user / 20 admin steps), guides, Help assistant, sign-in pages | Browser-checked; guide-in-sync test |
| Backup and restore scripts | Run again on 2026-12-29 with the current code: backup taken, restored into a throw-away site, dropped |
| Management Dashboard (headline numbers vs previous period, trends, units side by side, needs-attention list) | 8 tests; browser-checked; reads only what the user may read |
| Printed forms: plan, run, reconciliation (A4, DRAFT stamp, sign-off boxes) | Rendered from real practice records in tests; plan sheet fits one page |
| Editable proposed policy, KPI definitions with targets, and CSS-RMS link settings with a safe test button | 13 tests; policy switch-on creates the real rules |
| Organization history: every structural change recorded with a fingerprint; tree viewable as of a past date | 7 tests including tamper detection and access |

## Things to know about how approvals behave
* A person holding only the CSS approver role cannot be picked on a company-wide rule: they also need ordinary ERPNext access to the company. (Tested, documented in the guide.)
* Once a Production Plan rule is active, the practice-run builder stops with a clear message. Build the practice run first.
* A plan approved before snapshots existed must be cancelled and amended before new runs.

## Not done
| # | Item | Who | Notes |
|---|---|---|---|
| 1 | Management reviews the proposed approval policy and presses Switch on | Needs CSS | Proposed table is pre-filled and editable in Approval Policy; nothing is in force until switched on |
| 2 | Real data: units, warehouse owners, products, recipes, machine capacities, quality limits, named users | Needs CSS | Everything now loaded is labelled STARTER |
| 3 | Staging/production server and rehearsal of install, upgrade, backup and restore there | Needs a server | `deploy/STAGING.md` has the steps. Provider: InterServer. The RMS server (1 slice: 1 CPU, 2 GB, 40 GB) is too small for ERPNext: plan 8 GB, 4 CPU, 80 GB or more, as a separate server |
| 4 | Create a fresh RMS key for the real Production server, paste it into Attendance Settings, and pull a few past days to see real rows | Needs a server | The RMS endpoint is live (a test key returned status 200 and 0 rows for one day; that key was then switched off). Real rows have not been seen yet |
| 5 | Management reviews the KPI definitions and targets | Needs CSS | Editable in KPI Definitions; proposed targets are pre-filled |
| 6 | History for machine rates, loss tolerances and quality specifications | Built | Each approval and withdrawal is recorded; Rates and Limits As Of shows what applied on a past date. Shifts, items, recipes and other masters are covered too (item 20) |
| 7 | Real contact email | Needs CSS | Placeholder in `hooks.py` |
| 8 | Branch protection on `main` (require the check and a review) | Repository owner | Currently none |
| 9 | Acceptance with real users on real stock before any live factory use | Needs CSS | Not claimed anywhere |

| 10 | Maintenance calendar with a named owner for each task (`docs/MAINTENANCE_CALENDAR.md`) | Needs CSS | Written; owners are blank until CSS names them |

| 11 | Accounts and inventory: accountant reviews the standard chart, checks tax (ERPNext's automatic Nigeria template is 5%; Nigerian VAT is 7.5%), adds bank accounts and opening balances; CSS supplies real items, warehouses, opening stock, suppliers, customers | Needs the accountant and CSS | Company basics and the Readiness Checklist are built; nothing else is invented |

| 12 | Assistant: live figures, pending approvals, where-is, jobs and typo tolerance are built and tested. Not built: attachments, charts in chat, spoken replies; the optional AI mode needs an API key from CSS | Optional | The built-in assistant needs no key and no internet access to the AI service |

| 13 | Agreement items 1 to 7 (reorder and turnover, overtime, staffing advice, cost per unit, one report status, pre-shift ready check, independent auditor, clickable dashboard figures) | Built | Reorder and Turnover, Overtime, Staffing and Output, Cost per Unit reports; status on every run and a count on the dashboard; Shift Readiness Check (compulsory only if an administrator switches it on in Policy Settings); CSS Auditor read-only role; every dashboard figure opens its records |
| 14 | Cost per unit covers energy only. Materials, labour and repairs need cost rates CSS has not given | Needs CSS | Never guessed. Reorder points need lead time and safety stock set on each item |
| 15 | Overtime uses 8 hours as the standard day (the agreed 9-hour day less a 1-hour break); confirm with Dr Eniloa (agreement section 13) | Needs CSS | Editable in Attendance Settings |

| 16 | Checked end to end: unapproved materials are refused at the stock entry (approved substitutes are listed on the run); output recorded while the machine was stopped all shift is now flagged and capacity is checked against running time; stock cannot go below zero on the site setting, but ERPNext lets each item override it, so the Readiness Checklist now names any item that does | Built | Quantity differences from the recipe are caught by the reconciliation tolerance, not by a flag on the run |

| 17 | Release Readiness Checklist (30 lines: software, deployment, CSS data, policy, accounts and stock, integration, operations, acceptance) | Built | Ten lines are tested by the system; the rest need a named owner and evidence |
| 18 | Cost per unit now includes materials consumed, labour (person-hours x a rate CSS supplies in Attendance Settings), energy and repairs; any missing part is named and the row says Complete: No | Built | Needs the labour rate and stock entries on runs |
| 19 | Change log for other settings (shifts, calendars, downtime reasons, items, machines, recipes, warehouses, units, policy and KPI settings): Configuration Changes report | Built | Uses Frappe's own change log, which an administrator with database access could alter; the tamper-proof history remains only for rates, tolerances, specifications and the organisation chart |

| 20 | Dated, fingerprinted history now also covers production calendars, recipes (BOM), shifts, downtime reasons, KPI definitions, items, machines, warehouses and units of measure (Rates and Limits As Of, kind filter). Only real changes add a line; deletion adds a Withdrawn line | Built | Records that existed before this change show from the day history began |
| 21 | Dashboard report-status counts seen in a browser with real runs (phone and desktop, no page errors) | Done | Test runs were removed afterwards |
| 22 | Year change: a daily job now creates a fiscal year for any company that has none covering today (found on 1 January 2027, when postings would have failed); the checklist also tests that a production calendar covers today. Starter calendars last one month, so real ones must be renewed | Built | Production calendars are not renewed automatically: CSS sets their dates |
