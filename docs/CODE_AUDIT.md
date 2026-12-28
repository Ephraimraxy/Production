# CSS Group Core — Code-Level Audit

**Review target:** `main` at `b7b9c9774871cf75e94ac6af5e764bb8590ebaf0`; remediation merged via PR #4 at `3150aad`
**Review date:** 2026-12-19
**Scope:** source-level review of permissions, management reporting, quality release controls, maintenance/safety events, batch genealogy, installation hooks and test coverage.
**Method:** GitHub source inspection plus the local runtime verification recorded below. This is not a penetration test or production acceptance.

**Release state update (2026-12-24):** PR #5 merged to `main` at `0c52b31`. Its CI run `51376248952` and post-merge `main` run `51378580769` passed, resolving the Spare Part Watch legacy-fixture failure described below.

**Status update (2026-12-28):** PR #6 (the dynamic administration centre) has since merged, and so have PRs #7 to #12: security hardening and KPI reports and cards (#7), the dark-blue restyle and labelled starter data with a practice run (#8), role-based and CSS-branded login pages (#9, #10), and the guided tour, plain-language guides, Help assistant and administrator "sign in as" (#11, #12). Every merged pull request had a passing `tests` check. The sections below describe the code at the time of each review and are kept as history. See "Current status" in `README.md` for what is done, what is placeholder data and what is still open.

## Release-candidate verification update — 2026-12-23

The audit and operational implementation changes were developed on `release/100-percent-candidate` and merged into `main` via PR #4 at commit `3150aad`.

Verified in disposable local Frappe 16.66.0 / ERPNext 16.64.0 environments:
- 135 Python files passed AST parsing.
- `bench build --app css_group_core` completed successfully.
- The baseline candidate passed 163 focused tests on `cssgroup.localhost` and 163 on `restore-test.localhost`.
- After the permission changes, app-scoped sync and `after_migrate()` ran on `restore-test.localhost`, where all 163 app tests passed again.
- An earlier local rerun on an existing site reported 129 app tests as `OK`, then `bench run-tests` exited with an error while preloading ERPNext Company test records because that site has an overlapping Fiscal Year (`2026-2027`). The separate clean-site CI runs below passed.
- GitHub Actions run 51353783290 exposed an install-order defect: CI inserted its Company fixture before `after_migrate()` provisioned the app's scope fields, so Warehouse hooks queried a missing `css_organizational_unit` column. The workflow was changed to run `bench migrate` after app installation and before fixture creation, check for an existing Company, and run on candidate-branch pushes. Subsequent CI bootstrap failures are detailed below.
- Run 51355622284 then failed because Bench could not find its Redis cache service. Run 51356947128 passed migration but could not create the CI Company because ERPNext's standard `Warehouse Type: Transit` setup fixture was missing. Run 51358885296 completed migration and Company setup but failed during test-record preloading because the `Payment Gateway` DocType was missing; the `payments` app had been fetched but not installed. After adding all Bench Redis services, the Nigeria setup fixtures and `payments`, run 51361625061 passed clean-site installation, migration, fixture setup and the app test suite with Frappe 16.66.0 / ERPNext 16.64.0. Run 51362705971 also passed on commit `0620c9f`; its logs report 56 Frappe tests and 134 app tests passing, including the real-user scope test with write/delete denial assertions. Run 51364697028 passed the CSS asset build, migration from baseline commit `ab4d206`, clean-site setup and test suite. PR #4 merged the candidate into `main` at `3150aad`. The final candidate run, 51370711574, failed because `test_spare_part_watch_computes` called validation without the newly required organizational-unit/warehouse scope. PR #5 corrected the fixture; 34 affected local tests passed, and CI run 51376248952 passed asset build, upgrade migration, clean-site setup and tests (57 old-category tests and 141 app tests). PR #5 merged at `0c52b31`; post-merge run 51378580769 passed, resolving that regression. The earlier failure remains relevant as historical evidence that the merge gate did not require a passing check, but it is no longer the current CI result.
- The quality boundary module passed 15/15 direct `unittest` cases on Frappe 16.66.0. The real-user permission test passed 1/1 on each local site and now includes a same-company create and an other-company create denial.
- Database-backed tests create real users, two Companies, separate unit trees, unit assignments and Company `User Permission` records. They verify scoped lists, Frappe Link-picker results and document-read boundaries across unit, company and unscoped users.
- Focused tests cover migration/idempotence of legacy unit permissions, preservation of DocType-specific legacy permissions, duplicate assignment rejection and role-authorized unit creation.
- App-scoped synchronization and `after_migrate()` now complete on both local sites. Each has all 36 scope fields, the access DocType and workspace link; no legacy unit permissions were present and `allow_tests` remains `False`.
- The recreated restore site was restored from `20261219_135021-cssgroup_localhost`.
- Both sites retained 7 Stock Ledger Entries.
- `MAT-STE-2026-00001` remained Draft.
- `allow_tests` remained `False`.
- `allow_tests` was rechecked as `False` on both sites after the latest test attempt.
- No stock transaction or costing transaction was created. Integration fixtures were cleaned/rolled back; no temporary Company or unit records remain.

Permission integration tests have run on both `restore-test.localhost` and `cssgroup.localhost`. The additional company-scope create test passed on both. Upgrade migration from a prior schema snapshot and live operational acceptance remain unproven. The tests do not close the full permission matrix, real Stock Entry integration, costing, approved factory configuration or production rollout.

## Executive assessment

The app has a meaningful modular foundation, evidence-oriented DocTypes, effective-dated controls, source links and focused unit tests. The largest remaining risks are not missing menus: they are permission integration, correctness of management indicators, quality-release enforcement at stock boundaries, and proving the complete workflows against a disposable test database.

**No persistent production data was changed during this review.** Disposable permission-test records were created in the isolated restore-site test transaction and cleaned/rolled back. No stock transaction, costing transaction, routing approval or factory process was created.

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
**Severity: High | Status: Deny-only hook semantics confirmed; scoped-record integration partially verified**

Frappe 16.66.0's `has_controller_permissions()` implementation treats controller hooks as deny-only: `False` denies, while `True` does not grant access that native role permissions do not already allow. Native role permission checks and native User Permission checks are evaluated separately for documents and queries.

**Required fix:** retain native DocType role permissions as the required baseline; use scope query conditions and deny hooks only to restrict, and validate write/create/submit/cancel independently. Test read, write, create, submit, cancel and link-field access with real users and System Manager.
**Remediation evidence:** unit grants now use the app-owned `CSS Organizational Unit Access` DocType because native Frappe User Permissions are exact-value based. `after_migrate()` migrates eligible legacy assignments idempotently; Company grants remain native. Hook signatures use Frappe v16's `ptype` argument. On both local sites, real-user tests confirm allowed/denied organizational-unit master lists, Link-picker results, scoped `CSS Energy Reading` lists and document reads, role-authorized unit creation, and company-scoped record creation/denial. The full permission matrix across all scoped DocTypes and mutation/report/API paths remains pending.

### AUD-003 — Maintenance event status model makes submitted events appear completed
**Severity: High | Status: Partially remediated; closure workflow pending**

`CSSMaintenanceEvent.set_status()` sets every submitted event (`docstatus == 1`) to `Completed`. Submission validation requires work-performed text and evidence, but does not require `completed_at`. Therefore a submitted breakdown/repair can be marked Completed without a completion timestamp. The management report counts maintenance exceptions only when status is Open or Planned, while selecting submitted records only. Consequently its submitted maintenance exception count can be zero even when a submitted event represents an unfinished repair.

**Required fix:** separate lifecycle state from ERPNext docstatus. Define explicit states (e.g. Planned, Open/In Progress, Completed, Cancelled) with valid transitions. Require completion timestamp and completion evidence only when transitioning to Completed. Make the report count unresolved events by lifecycle state. Add tests for preventive, breakdown, in-progress and completed events.
**Remediation evidence:** Maintenance Event now separates `lifecycle_status` from docstatus and supports Planned/Open/In Progress/Completed/Cancelled. A submitted Completed event requires `completed_at`; management counts non-completed lifecycle states as unresolved. Focused tests passed on 2026-12-21.

### AUD-004 — Finished-product batch release is not enforced at the manufacture receipt boundary
**Severity: High | Status: Source remediation completed; ERPNext fixture integration pending**

`quality.py::validate_stock_entry_quality_release()` skips every Stock Entry item row without `s_warehouse`, then checks both Incoming and Finished Product dispositions for rows with a source warehouse. A normal Manufacture finished-goods receipt is a target-warehouse row (`t_warehouse`) and can therefore bypass this hook. Conversely, source rows in unrelated stock movements can be subjected to both Incoming and Finished Product release checks.

**Required fix:** branch by Stock Entry purpose and row direction. Enforce incoming release at the actual receipt/acceptance boundary and finished-product release on the manufacture receipt before finished stock can be accepted/issued. Define how transfers, material consumption, returns, by-products and WIP behave. Add integration tests proving rejected/unreleased batches cannot cross the intended boundary and legitimate unrelated movements are not blocked. Do not create or submit real stock entries to test this; use isolated test fixtures and rollback.
**Remediation evidence:** Stock Entry validation now branches by purpose and direction. Manufacture target finished rows check Finished Product release; raw/receipts and consumption branches check Incoming release. Purchase Receipt validation now links incoming batch release. The quality boundary module passes 15/15 direct tests, including Purchase Receipt Incoming release and Delivery Note unit-resolution checks. Clean-site ERPNext integration and policy-dependent return/WIP cases remain pending.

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
**Severity: High | Status: Partial; broader multi-company matrix pending**

The visible app-permission test covers three allowed roles and unrelated-role denial. It does not establish full multi-company isolation across all scoped DocTypes, list queries, direct document reads, report execution, linked documents, attachments, exports and API paths.

**Required fix:** build a parameterized integration matrix with at least two companies, two units, users scoped to each unit/company, and an unscoped user. Test list/get/read/write/create/submit/cancel, report rows, links, batch genealogy, files/attachments, and REST/API access. Verify direct SQL/report paths cannot leak records. Keep System Manager behavior explicit.
**Remediation evidence:** on `restore-test.localhost`, the isolated integration test creates two Companies, multiple units, a unit-scoped user, a company-scoped user and an unscoped user. It verifies unit master/list-picker access, scoped `CSS Energy Reading` lists and direct read permission, including denied sibling-unit and other-company records. It also verifies that a company manager retains write/delete on in-scope records but is denied those operations on another Company's record. Fixtures leave no records behind. This does not cover all scoped DocTypes, reports, attachments, exports or APIs; cross-company acceptance remains open.

### AUD-008 — Scope boundary is intentionally incomplete and must remain visible
**Severity: Medium | Status: Confirmed/documented limitation**

The README correctly states that the scope hooks cover a defined DocType list only and do not secure raw SQL, integrations bypassing Frappe permissions, or unlisted transactions. The reviewed app also relies on manual unit assignment for existing records.

**Required fix:** maintain a machine-readable coverage register of every DocType and endpoint carrying company/unit data. Add hooks or explicit permission checks for every in-scope source document. Do not describe the current model as complete site-wide tenant isolation.

### AUD-009 — Upgrade migration and asset-build evidence are not yet CI-verified
**Severity: High | Status: Clean-install, upgrade migration and asset-build CI passed**

The reviewed `main` commit had no CI checks. The release-candidate workflow installs pinned Frappe 16.66.0 and ERPNext 16.64.0, builds CSS assets, migrates a fresh site, provisions required setup fixtures, runs the CSS app tests, and migrates a site from baseline commit `ab4d206` to the current revision. Run 51364697028 passed those steps.

**Remaining acceptance:** keep CI green for subsequent changes, add lint/static checks if not covered by the app test runner, and rehearse production backup/restore separately. The Windows bind-mounted local full migration stalled; the clean and upgrade CI migrations are the verified results.

### AUD-010 — Submitted safety/maintenance records need stronger lifecycle and correction controls
**Severity: Medium | Status: Coverage gap**

The reviewed controllers enforce evidence at submission, but do not consistently establish immutable submitted business fields, linked correction/amendment history, named ownership, review/verification and closure evidence for all event types. The DocTypes expose `amended_from`, but the reviewed controllers do not implement a common correction policy.

**Required fix:** define a common event lifecycle and correction pattern. Preserve submitted originals; corrections must be linked, reasoned, attributable and approved. Add tests that submitted source evidence and facts cannot be silently rewritten.

### AUD-011 — Spare-part stock totals can cross organizational boundaries
**Severity: Medium | Status: Same-company explicit sharing implemented; rollout data pending**

`CSSSparePartWatch.validate()` previously read `Bin` rows with `ignore_permissions=True` and could include stock from every Company and unit. CSS approved explicit sharing within a Company. The implementation now limits stock queries to active Warehouses assigned to the watch's unit or explicitly shared with it through the Warehouse form. It rejects cross-company/inaccessible-unit shares, out-of-scope selected Warehouses, and calculations when no Warehouse scope is configured. The Material Request action derives Company and organizational unit from selected watches and rejects mixed-unit requests. Nine focused tests passed locally; CI run 51376248952 and post-merge run 51378580769 passed.

The same-company share path also passed one database-backed integration test on `restore-test.localhost`; the created Warehouse, organizational units and child rows were removed. The local test site retained 7 Stock Ledger Entries, `MAT-STE-2026-00001` remained Draft, and `allow_tests` remained `False`.

**Remaining acceptance:** assign real Warehouse/unit mappings during rollout. No Warehouse shares or stock movements were created in a production site.

## Priority order

1. AUD-002 and AUD-007: prove and repair v16 permission behavior and cross-company isolation.
2. AUD-001: correct app-entry role coverage.
3. AUD-004: correct quality release enforcement at stock boundaries.
4. AUD-003 and AUD-005: repair maintenance and incident lifecycle/KPI semantics.
5. AUD-009: CI, clean migration and asset-build gate.
6. AUD-011: complete inventory visibility rules after CSS approves warehouse-sharing policy.
7. AUD-006, AUD-008 and AUD-010: dashboard layer, coverage register and event correction governance.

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

The runtime tests used local sites; no production site was accessed. No penetration test or CSS operational acceptance was performed. Findings labelled High are implementation priorities, not proof of a live-site exploit. Full Bench migration remains unverified, and permission integration has not been rerun on the original local site after synchronization.
