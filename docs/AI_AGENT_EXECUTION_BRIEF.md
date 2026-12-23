# AI Agent Execution Brief — CSS Group Core Audit Remediation

You are the implementation agent for `Ephraimraxy/Production`. Treat `README.md`, `docs/CODE_AUDIT.md`, and the complete project `IDEA.md` requirements as controlling context.

## Mission
Remediate the audit findings in priority order with working code, regression tests, migrations and evidence. Do not stop after producing another plan or a list of recommendations. Work in a feature branch and open a pull request. Do not push unreviewed changes directly to `main`.

## Mandatory first steps
1. Read the entire `docs/CODE_AUDIT.md`, `README.md`, relevant DocType JSON/controllers/hooks/tests, and full `IDEA.md` if available.
2. Confirm the checked-out branch and exact base SHA. Preserve all existing work. Never use `git reset --hard`, `git clean`, or destructive checkout commands.
3. Reproduce each finding on isolated disposable Frappe 16.66.0 / ERPNext 16.64.0 test sites. Record commands, outputs, and failing tests before changing code.
4. Keep `allow_tests` disabled except for the exact test invocation, then set it back to false even on failure.

## Required implementation order

### Phase 1 — Access control (AUD-001, AUD-002, AUD-007, AUD-008)
- Fix app-entry allow-list so every intended CSS operational role can enter the workspace.
- Investigate Frappe v16 `has_permission` hook return semantics. Prove the correct contract on v16.66.0. Do not blindly return True if that would bypass native DocType role permissions.
- Build multi-company / multi-unit integration fixtures and test list, direct get, read, write, create, submit, cancel, report execution, link validation, batch genealogy, attachment access and API paths.
- Inventory every company/unit-bearing DocType, Script Report, whitelisted method and raw SQL query. Add explicit permission enforcement where required.
- Preserve System Manager access deliberately; deny unscoped users by default.

### Phase 2 — Quality stock boundaries (AUD-004)
- Inspect ERPNext v16 Stock Entry purposes and row semantics.
- Enforce Incoming and Finished Product batch release at the correct transaction boundaries. Handle Manufacture receipts, Purchase Receipts, transfers, material consumption, returns, WIP and by-products explicitly.
- Prevent both bypasses and false-positive blocking. Add isolated integration tests.
- Never submit a real stock movement to test this.

### Phase 3 — Maintenance and safety lifecycles (AUD-003, AUD-005, AUD-010)
- Separate document docstatus from operational lifecycle status.
- Support planned/open/in-progress/completed/cancelled maintenance with explicit transitions and completion timestamp/evidence.
- Support incident investigation ownership, status, due dates, evidence, corrective-action verification and closure.
- Preserve submitted records. Implement linked, reasoned, attributable corrections/amendments; no silent edits.
- Ensure management metrics count unresolved items, not all historical incidents or stale flags.

### Phase 4 — Reporting (AUD-006)
- Keep the Script Report as a source-linked detail report.
- Add management dashboard charts/cards only after KPI definitions and permission filtering are tested.
- Distinguish No Data, Not Configured, and actual zero.
- Define each metric's numerator, denominator, date basis, units and source DocTypes in documentation.

### Phase 5 — CI and migration (AUD-009)
- Add CI for pinned Frappe/ERPNext v16-compatible environment, MariaDB and Redis.
- Run formatting/lint/static checks, focused tests, full app tests, clean install/migrate, upgrade migration and asset build.
- Retain logs and artifacts. Do not claim a check passed unless the workflow actually passed.

## Non-negotiable safeguards
- Do not create or invent CSS company structures, factory processes, routings, operation sequences, workstations, machine rates, formulas, quality limits, safety thresholds or approvals.
- Do not create or submit operational production records or stock transactions as shortcuts.
- `MAT-STE-2026-00001` must remain Draft. Do not modify or submit it.
- Do not introduce zero-value stock movements, sample costing, or production acceptance without explicit approval.
- Keep TEST fixtures clearly labelled and isolated from production.
- Do not expose employee health or mental-wellbeing information.
- Do not deploy to live CSS-RMS resources.

## Delivery requirements
For every phase:
1. Implement code and tests.
2. Run the focused test module and relevant integration tests on both isolated sites where available.
3. Run the complete app suite when feasible.
4. Record actual command, exit code, test count and site/version.
5. Update `README.md` and `docs/CODE_AUDIT.md` with status and evidence; do not mark a finding closed based only on code changes.
6. Commit a coherent change and open/update a PR against `main`.
7. Report completed, failed, blocked and not-run checks separately.

Continue through all phases without asking the user to approve each obvious engineering step. Ask only when a decision requires actual CSS policy, authorized business data, costing, factory process data or approval.
