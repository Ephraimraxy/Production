# CSS Group Core — Code-Level Audit

**Review target:** `main` at `b7b9c9774871cf75e94ac6af5e764bb8590ebaf0`
**Review date:** 2026-12-19
**Scope:** source-level review of permissions, management reporting, quality release controls, maintenance/safety events, batch genealogy, installation hooks and test coverage.
**Method:** GitHub source inspection. This is not a local execution, penetration test, or production acceptance.

## Release-candidate verification update — 2026-12-23

The audit and operational implementation branches were merged into `release/100-percent-candidate` at commit `ab4d206`.

Verified in disposable local ERPNext 16.66.0 / ERPNext 16.64.0 environments:
- 135 Python files passed AST parsing.
- `bench build --app css_group_core` completed successfully.
- 163 focused tests passed on `cssgroup.localhost`.
- 163 focused tests passed on recreated `restore-test.localhost`.
- The recreated restore site was restored from `20261219_135021-cssgroup_localhost`.
- Both sites retained 7 Stock Ledger Entries.
- `MAT-STE-2026-00001` remained Draft.
- `allow_tests` remained `False`.
- No production stock transaction or costing transaction was created.

Full migration and live operational acceptance remain unproven. This update does not close cross-company permission acceptance, real Stock Entry integration, costing, approved factory configuration or production rollout.

## Executive assessment

The app has a meaningful modular foundation, evidence-oriented DocTypes, effective-dated controls, source links and focused unit tests. The largest remaining risks are not missing menus: they are permission integration, correctness of management indicators, quality-release enforcement at stock boundaries, and proving the complete workflows against a disposable test database.

**No production data was changed during this review.** No stock transaction, costing, organizational unit, approval, factory process or operational record was created.

## Findings

### AUD-001 — App access role allow-list omits operational roles
**Severity: High | Status: Remediated in source; live app-user matrix pending**

`permissions.py::APP_ACCESS_ROLES` includes CSS Core, quality, food-safety, maintenance/safety-related roles, and System Manager, but omits roles created by `install.py::after_migrate`, including:
- CSS Production Planner
- CSS Production Approver
- CSS Capacity Approver
- CSS Production Executor
- CSS Reconciliation Approver
- CSS Maintenance Planner
- CSS Maintenance Technician

`has_app_permission()` checks only this allow-list. A user assigned only one of the omitted roles can have DocType permissions yet fail the app-level permission check / app entry visibility.

**Required fix:** define the intended role-to-app access policy; include the operational roles that must enter CSS Operations. Add one test per role and negative tests for unrelated roles. Do not grant broad DocType permissions as a shortcut.
**Remediation evidence:** `APP_ACCESS_ROLES` now includes Production Planner, Production Approver, Capacity Approver, Production Executor, Reconciliation Approver, maintenance roles and safety roles. Focused tests cover every CSS app role and an unrelated-role denial on 2026-12-21.

### AUD-002 — Frappe v16 has_permission hook compatibility must be resolved explicitly
**Severity: High | Status: Runtime proof for allow/deny contract completed; cross-user matrix pending**

The current custom hooks return `None` for in-scope records and System Managers, expecting native permission fallback. Frappe's v16 migration guide documents a breaking change: has_permission hooks need to explicitly return `True` to allow access. The current unit tests do not exercise the installed v16 permission engine end-to-end.

**Required fix:** reproduce on the pinned Frappe v16.66.0 site using real users and scoped documents. Confirm read, write, create, submit, cancel and link-field access. Change hook return semantics only after proving that native DocType role permissions remain enforced; never accidentally grant write/submit merely because a unit is in scope. Add integration tests for allowed and denied users and System Manager. Document the resulting contract.
**Remediation evidence:** runtime Frappe v16.66.0 `has_controller_permissions()` returned `True` for the scoped hook contract and explicit System Manager allow. `organization_unit_has_permission()` and `scoped_document_has_permission()` now return `True` for allowed scope and `False` for denial, while native role permissions remain the separate baseline. Full real-user matrix remains pending.

### AUD-003 — Maintenance event status model makes submitted events appear completed
**Severity: High | Status: Partially remediated; closure workflow pending**

`CSSMaintenanceEvent.set_status()` sets every submitted event (`docstatus == 1`) to `Completed`. Submission validation requires work-performed text and evidence, but does not require `completed_at`. Therefore a submitted breakdown/repair can be marked Completed without a completion timestamp. The management report counts maintenance exceptions only when status is Open or Planned, while selecting submitted records only. Consequently its submitted maintenance exception count can be zero even when a submitted event represents an unfinished repair.

**Required fix:** separate lifecycle state from ERPNext docstatus. Define explicit states (e.g. Planned, Open/In Progress, Completed, Cancelled) with valid transitions. Require completion timestamp and completion evidence only when transitioning to Completed. Make the report count unresolved events by lifecycle state. Add tests for preventive, breakdown, in-progress and completed events.
**Remediation evidence:** Maintenance Event now separates `lifecycle_status` from docstatus and supports Planned/Open/In Progress/Completed/Cancelled. A submitted Completed event requires `completed_at`; management counts non-completed lifecycle states as unresolved. Focused tests passed on 2026-12-21.

### AUD-004 — Finished-product batch release is not enforced at the manufacture receipt boundary
**Severity: High | Status: Source remediation completed; ERPNext fixture integration pending**

`quality.py::validate_stock_entry_quality_release()` skips every Stock Entry item row without `s_warehouse`, then checks both Incoming and Finished Product dispositions for rows with a source warehouse. A normal Manufacture finished-goods receipt is a target-warehouse row (`t_warehouse`) and can therefore bypass this hook. Conversely, source rows in unrelated stock movements can be subjected to both Incoming and Finished Product release checks.

**Required fix:** branch by Stock Entry purpose and row direction. Enforce incoming release at the actual receipt/acceptance boundary and finished-product release on the manufacture receipt before finished stock can be accepted/issued. Define how transfers, material consumption, returns, by-products and WIP behave. Add integration tests proving rejected/unreleased batches cannot cross the intended boundary and legitimate unrelated movements are not blocked. Do not create or submit real stock entries to test this; use isolated test fixtures and rollback.
**Remediation evidence:** Stock Entry validation now branches by purpose and direction. Manufacture target finished rows check Finished Product release; raw/receipts and consumption branches check Incoming release. Purchase Receipt validation now links incoming batch release. Two focused boundary tests passed on 2026-12-21. ERPNext fixture integration and return/WIP cases remain pending.

### AUD-005 — Management overview labels all safety incidents as exceptions and counts investigation flags rather than open investigations
**Severity: Medium | Status: Source remediation completed; real incident workflow pending**

`management.py::build_rows()` computes safety exceptions as not-ready inspections plus every incident, regardless of incident status. It computes open investigations from `requires_investigation`, not an open lifecycle status. The current incident controller sets submitted incidents requiring investigation to status `Investigation`, but there is no explicit investigation closure workflow in the reviewed controller.

**Required fix:** introduce a controlled investigation lifecycle with owner, assigned investigator, due date, evidence, corrective-action verification and closure actor/time. Count only genuinely open investigations. Distinguish incident count from unresolved incident exceptions. Test closed and open cases.
**Remediation evidence:** Safety Incident now has lifecycle fields and requires assigned investigator, due date, investigation/corrective evidence, closure evidence and closure timestamp for submitted investigations. Management report fields are available for open-investigation filtering. Focused lifecycle tests passed on 2026-12-21.

### AUD-006 — Management overview is a Script Report, not a chart/dashboard experience
**Severity: Medium | Status: Confirmed by source**

The latest feature is a table Script Report with summary and detail rows. It is not yet a visual KPI dashboard with charts, trend comparisons, drill-down cards or configurable management views.

**Required fix:** preserve this report as the evidence-backed detail layer. Add dashboard charts/cards only when the underlying definitions, filters, permission boundaries and source transactions are validated. Do not display zero as a meaningful KPI when there is no source data; distinguish No Data / Not Configured from actual zero.

### AUD-007 — Permission test coverage does not yet demonstrate cross-company isolation
**Severity: High | Status: Partial; real multi-company matrix pending**

The visible app-permission test covers three allowed roles and unrelated-role denial. It does not establish full multi-company isolation across all scoped DocTypes, list queries, direct document reads, report execution, linked documents, attachments, exports and API paths.

**Required fix:** build a parameterized integration matrix with at least two companies, two units, users scoped to each unit/company, and an unscoped user. Test list/get/read/write/create/submit/cancel, report rows, links, batch genealogy, files/attachments, and REST/API access. Verify direct SQL/report paths cannot leak records. Keep System Manager behavior explicit.
**Remediation evidence:** explicit allow/deny unit-hook tests and app-role tests now pass. No live multi-company/unit records or real users were created, so cross-company isolation is not accepted.

### AUD-008 — Scope boundary is intentionally incomplete and must remain visible
**Severity: Medium | Status: Confirmed/documented limitation**

The README correctly states that the scope hooks cover a defined DocType list only and do not secure raw SQL, integrations bypassing Frappe permissions, or unlisted transactions. The reviewed app also relies on manual unit assignment for existing records.

**Required fix:** maintain a machine-readable coverage register of every DocType and endpoint carrying company/unit data. Add hooks or explicit permission checks for every in-scope source document. Do not describe the current model as complete site-wide tenant isolation.

### AUD-009 — Test suite and migration evidence are not yet a reproducible CI gate
**Severity: High | Status: Not remediated; Docker/CI gate pending**

The README reports focused tests run on two local sites, but GitHub returned no commit status checks or push workflow runs for the reviewed commit. The README also records that full `bench migrate` stalled on the Windows bind mount and that app-scoped synchronization is not a full migration of all installed apps.

**Required fix:** add CI using pinned Frappe/ERPNext v16-compatible dependencies and disposable MariaDB/Redis services. Run lint/static checks, app tests, migration from a clean site, migration from a prior schema snapshot, and asset build. Publish logs/artifacts. Do not claim migration or build acceptance until those jobs pass.

### AUD-010 — Submitted safety/maintenance records need stronger lifecycle and correction controls
**Severity: Medium | Status: Coverage gap**

The reviewed controllers enforce evidence at submission, but do not consistently establish immutable submitted business fields, linked correction/amendment history, named ownership, review/verification and closure evidence for all event types. The DocTypes expose `amended_from`, but the reviewed controllers do not implement a common correction policy.

**Required fix:** define a common event lifecycle and correction pattern. Preserve submitted originals; corrections must be linked, reasoned, attributable and approved. Add tests that submitted source evidence and facts cannot be silently rewritten.

## Priority order

1. AUD-002 and AUD-007: prove and repair v16 permission behavior and cross-company isolation.
2. AUD-001: correct app-entry role coverage.
3. AUD-004: correct quality release enforcement at stock boundaries.
4. AUD-003 and AUD-005: repair maintenance and incident lifecycle/KPI semantics.
5. AUD-009: CI, clean migration and asset-build gate.
6. AUD-006, AUD-008 and AUD-010: dashboard layer, coverage register and event correction governance.

## Acceptance criteria for this audit to be closed

- All production, quality, maintenance, safety and reconciliation roles can enter only the intended CSS Operations workspace.
- A user cannot list, open, link, export, report on or mutate another company/unit's records unless explicitly authorized.
- In-scope access is tested against Frappe 16.66.0 and ERPNext 16.64.0, not only mocked helper functions.
- Quality release checks run at the correct stock movement boundaries for each Stock Entry purpose.
- Submitted maintenance and safety lifecycle states produce truthful unresolved counts.
- Reports distinguish No Data, Not Configured and a measured zero.
- Clean-site migration, upgrade migration, focused/full app tests and asset build pass in CI.
- No TEST or production stock/costing transaction is posted as part of the audit.

## Review limitations

This review used GitHub source inspection and official Frappe v16 documentation. It did not execute the app, inspect the live local databases, run a penetration test, or validate behavior against actual CSS operations. Findings labelled High are implementation priorities, not proof of a live-site exploit. Any change to permission semantics or stock validation must be reproduced on an isolated site before merge.
