# CSS Group Core

CSS Group Core adds the organizational hierarchy and scoped access foundation for CSS Group's ERPNext site.

## Current model

`CSS Organizational Unit` represents a Group, a linked ERPNext Company, a Factory, a Department, a Production Unit, or a Production Line. Each non-Group unit is linked to its legal Company. Parent types and company consistency are validated on the server.

ERPNext `Company`, `Asset`, and `Workstation` records remain the source of truth for legal entities and equipment. This app does not duplicate stock, manufacturing, accounting, or machine records. Workstation job capacity is not treated as an hourly throughput figure.

## Administrative configuration centre

The role-restricted `CSS Administration` workspace provides entry points for the organizational hierarchy, products, BOMs, Routings, Workstations, quality controls, and approval setup. CSS Core Managers can maintain organizational units and the available unit types. Existing Group, Company, Factory, Department, Production Unit, and Production Line types are seeded as editable defaults; administrators can add custom types and configure which parent types are allowed without changing application code. The required Company-node and root semantics remain validated server-side.

Organizational unit display names, type, parent, legal Company, and active state can be changed through the form. Structural changes require a reason and are captured in Frappe Version history. The impact preview counts descendant units, scoped operational records, user grants, and warehouse shares; it warns that inherited access/report scope may change. Existing operational documents remain linked to their stable unit identifiers rather than being rewritten. Active descendants must be deactivated before their parent can be deactivated.

Products, UOMs, BOMs, Routings, Workstations, and Workflow definitions use ERPNext's own configurable masters. The workspace links to native Frappe Workflow, Workflow Action, Assignment Rule, and Notification setup; those permissions remain controlled by ERPNext (normally System Manager). Effective-dated approvals and specifications remain the mechanism for approved, historical production/quality configurations. Custom automatic delegation and escalation behavior, and effective-dated organization-tree snapshots, are not implemented by this first administration slice.

## Audit remediation and verification (2026-12-23)

The audit remediation branch now includes source and focused-test fixes for app-entry roles, Frappe v16 hook return semantics, stock-boundary quality checks, maintenance lifecycle status and safety investigation lifecycle fields.

- Frappe v16.66.0's `has_controller_permissions()` is deny-only: `True` does not grant access beyond native role permissions.
- The app allow-list now includes the production, capacity, reconciliation, maintenance and safety operational roles.
- Stock Entry validation now distinguishes Manufacture finished receipt, incoming receipt/consumption and transfer boundaries by purpose and row direction.
- Purchase Receipt validation now checks incoming batch release where an active incoming Quality Specification applies.
- Maintenance lifecycle status is separate from docstatus; submitted Completed events require a completion timestamp.
- Safety incidents require assigned investigation owner, due date, investigation/corrective evidence and closure evidence for applicable investigations.
- The original-site remediation suite passed 26/26 focused tests.
- Live stock safeguards remained unchanged: 7 Stock Ledger Entries, `MAT-STE-2026-00001` remained Draft, and `allow_tests=False`.
- On 2026-12-23, the quality boundary module passed 15/15 direct `unittest` cases on Frappe 16.66.0. The real-user cross-company permission test passed 1/1 on both local sites, including an allowed same-company create and a denied other-company create.
- The permission tests left no temporary Company, organizational unit, access assignment or test user; both sites still have 7 Stock Ledger Entries, the protected Stock Entry remains Draft, and `allow_tests=False`.
- The warehouse-sharing change passes 9/9 focused tests and 1/1 database-backed same-company Warehouse-sharing test on `restore-test.localhost`; test warehouses and units were removed afterward.

This did not establish full permission or stock-movement acceptance. The 2026-12-23 isolated permission test now uses real users, two Companies, separate unit trees, `CSS Organizational Unit Access` assignments, Company `User Permission` records, scoped-list and Link-picker queries, document-read checks on `CSS Energy Reading`, role-authorized unit creation through `frappe.has_permission`, and company-scoped operational-record create/deny behavior. It does not cover every scoped DocType or every API/report/export path.

An earlier local rerun on an existing site reported 129 app tests as `OK`, then exited with an error while preloading ERPNext Company test records because that site has an overlapping Fiscal Year (`2026-2027`). This does not invalidate the separate clean-site CI result below. `allow_tests` was restored to `False`.

CI run `51355622284` failed because the workflow did not provide Bench's Redis cache service. Run `51356947128` completed migration but failed while creating the test Company because ERPNext's standard `Warehouse Type: Transit` setup fixture was absent. Run `51358885296` then completed migration and Company setup but failed during test-record preloading because the `Payment Gateway` DocType was missing; the `payments` app had been fetched but not installed. Those setup issues were corrected. CI run `51361625061` passed clean-site installation, migration, fixture setup and the CSS app test suite with Frappe `16.66.0` and ERPNext `16.64.0`. Run `51362705971` also passed; its logs report 56 Frappe tests and 134 app tests passing, including write/delete denial assertions and the spare-part scope tests.

CI run `51364697028` passed the asset build, migration from the earlier `ab4d206` baseline, clean-site installation, and app tests. PR #4 merged the candidate into `main` at `3150aad`. The run for the final candidate commit, `51370711574`, failed because an older test called Spare Part Watch validation without the newly required organizational-unit/warehouse scope. PR #5 (`fix/spare-part-watch-test-fix`) corrected the fixture; local runs passed 34 affected tests, and CI run `51376248952` passed asset build, upgrade migration, clean-site install and tests (57 old-category tests and 141 app tests). PR #5 merged into `main` at `0c52b31`; post-merge CI run `51378580769` passed. The initial post-PR #4 main-branch failure was therefore resolved by the merged fixture fix. A follow-up local full `bench migrate` stalled at Frappe's DocType sync on the Windows bind mount and was stopped; app-scoped synchronization was used instead. The earlier local test rerun failure on the existing site was due to its overlapping Fiscal Year (`2026-2027`); do not conflate it with the passing clean-site CI runs.

## Production routing and approvals (migrated; operational validation pending)

`CSS Production Routing Approval` provides an evidence-backed, effective-dated approval record for an ERPNext Routing, Company, and production unit. Approval requires explicit, uniquely sequenced operations, Workstations assigned to the same unit, positive operation times and batch sizes, and attached process evidence with a recorded decision. Overlapping approvals are rejected, submitted approvals are immutable, and an approved Routing cannot be edited in place.

CSS Production Plan submission now requires the selected BOM's Routing to have exactly one submitted approval covering the plan's full date range. The approved reference is retained on the plan and generated Work Order. Work Order operations are checked against the BOM and approved Routing; Job Cards must refer to the matching Work Order operation and Workstation. Manufacturing Runs recheck the plan, approval, and Work Order link.

This is a validation layer, not a factory procedure or routing dataset. Both migrated sites currently have only a generic `Assembly` Operation and no Routing, Workstation, or approved operation rows. No production process, workstation, rate, or approval has been invented, and no records or stock movements were created. The manufacturing workflow remains blocked until CSS supplies and approves actual process data.

The CSS Operations workspace now links to the native Operation, Workstation Type, Workstation, and Routing masters, plus the CSS routing approval record. Routing forms filter Workstations by the selected organizational unit and provide early sequence, operation-time, and batch-size checks; server-side approval validation remains authoritative. Workstation forms distinguish parallel Job Capacity from hourly throughput. Capacity profiles and approval forms provide evidence and approval guidance.

Blank CSV templates generated from ERPNext Data Import metadata are available for [Workstations](./css_group_core/public/files/factory_configuration_templates/workstations.csv), [Routings and operations](./css_group_core/public/files/factory_configuration_templates/routings.csv), [Machine Capacity Profiles](./css_group_core/public/files/factory_configuration_templates/machine_capacity_profiles.csv), and [Routing Approvals](./css_group_core/public/files/factory_configuration_templates/routing_approvals.csv). They contain no sample operations, production rates, companies, units, or approvals. Populate them only from CSS-approved source information. Workstations and routings must reference existing ERPNext master records and an organizational unit; routing operations must use actual operation sequence, workstation, time, and batch-size data. Capacity profiles require supported output/labour rates and attached validation evidence. Routing approvals require attached process evidence and an approval decision, then must be submitted by an authorized approver. A CSV import creates records; it does not itself constitute approval.

## Access control

The app creates `CSS Core Manager` and `CSS Core User` roles. Native ERPNext role permissions remain required; CSS Core adds an organizational scope boundary using `CSS Organizational Unit Access` assignments for unit grants and native User Permissions for Company grants. A unit assignment includes that unit and its descendants unless `hide_descendants` is set. System Managers retain their normal ERPNext access.

Unit assignments use an app-owned DocType because Frappe's native User Permission grants an exact record, not its organizational descendants. `after_migrate()` copies eligible legacy global or `CSS Organizational Unit`-specific User Permissions into assignments and removes those migrated source rows; permissions scoped to another DocType are left unchanged. The app's query conditions, deny-only document hooks and server-side validation enforce scope while native role permissions remain the baseline. Tests verify descendant unit access in both lists and Frappe's Link picker.

After migration, CSS Core adds a `CSS Organizational Unit` link to Asset, Asset Maintenance, Asset Maintenance Log, Asset Repair, BOM, CSS Production Calendar, CSS Food Safety Control Point, CSS Food Safety Monitoring, CSS Quality Batch Disposition, CSS Quality Specification, Job Card, Maintenance Schedule, Maintenance Visit, Material Request, Production Plan, Purchase Receipt, Quality Action, Quality Inspection, Stock Entry, Stock Reconciliation, Warehouse, Work Order, and Workstation. Lists and document access are filtered by that link. For non-System Managers, new or changed records must have an active non-Group unit within the user's scope; linked scoped records must also be assigned and accessible. Some linked records inherit their unit automatically. Only a System Manager can reassign an existing record.

Existing records are not auto-assigned: scoped users cannot see them until a System Manager assigns an organizational unit. This boundary covers the listed DocTypes only; it is not complete site-wide isolation and does not by itself secure raw SQL reports, integrations that bypass Frappe permissions, or unlisted DocTypes such as purchasing and sales transactions. Approval workflows remain native and are not configured here.

## Production calendar and planning engine

`CSS Production Calendar` links a Company and organizational unit to an optional ERPNext Holiday List. It calculates monthly calendar, scheduled holiday, and working-day totals across the selected date range. Monday through Saturday are working days; Sundays are opt-in. Full-day holidays remove one scheduled workday and half-day holidays remove half a day. Weekly-off markers in the linked Holiday List do not override the calendar's Monday-Saturday/Sunday rule. A linked Holiday List must cover the full period.

The calendar is version-tracked and must be submitted before a CSS Production Plan can use it. The planning engine adds:

- `CSS Production Shift Pattern` for shift times, unpaid breaks, operating weekdays, and a default operator count.
- `CSS Machine Capacity Profile` for an effective-dated Workstation and Item capacity, with attached validation evidence and approval on submission. Its hourly rates are not inferred from ERPNext Workstation Job Capacity.
- `CSS Production Plan` for a requested target, selected submitted BOM/calendar, dates, warehouses, and planner-entered shift availability.
- Capacity-constrained allocation of the requested total in proportion to effective shift capacity, with annual, monthly, ISO-week, daily, and shift-level target and planned-quantity rollups. Period targets are calculated rollups, not independently approved monthly/weekly inputs.
- Material-feasibility checks using exploded stock BOM requirements and current unreserved quantity (`Bin.actual_qty - Bin.reserved_qty`) in the selected material warehouse.
- Exceptions for target shortfall, material shortage, and staffing below the capacity profile's required operators. An approver must document a decision before submitting a plan with exceptions.
- An idempotent link to a native ERPNext Production Plan created as a **Draft only** after CSS-plan approval. This does not submit a Work Order, transfer or consume stock, or post finished goods.

Workforce availability is manual planner input; HRMS is not installed or integrated. The material check is a current-stock snapshot, not a reservation, purchase plan, valuation check, or guarantee of future availability. Capacity and labour rates must be evidence-backed; the app does not create sample rates or operational plans. Overlapping shifts on one Workstation are rejected to prevent capacity double-counting. Comprehensive integrated acceptance remains outstanding.

## Manufacturing execution and reconciliation (migrated; operational validation pending)

The app source includes a shift-level `CSS Manufacturing Run` and `CSS Production Reconciliation`. Their DocTypes have been migrated to the local site, but no run or reconciliation records have been created, so the end-to-end workflow remains unvalidated.

A run is tied to one submitted CSS Production Plan shift allocation, its submitted ERPNext Work Order, and a submitted Job Card. It checks Company, organizational unit, item, BOM, warehouses, Workstation, and shift-time consistency. Actual time and completed quantity are read from Job Card time logs; each distinct logged Employee and their time are recorded as operator attribution, and those Employees supply the operator count. Any manually supplied operator count requires evidence. Downtime intervals must fit within actual Job Card time and cannot overlap.

Runs only reference already-submitted ERPNext Stock Entries; the CSS app does not create or submit transfers, consumption, manufacture, or receipt transactions. Reconciliation preserves each selected source detail's movement classification, warehouses, batch, and serial/batch bundle while separately summing quantities by Item and stock UOM. Output rows link to submitted Manufacture Stock Entry details for good output, recoverable by-products, scrap, and WIP. Damaged output and waste may instead be recorded as manual measurements, with evidence and batch/bundle linkage where the Item is batch-tracked. Classifications cannot exceed their linked Stock Entry detail quantities.

Reconciliation calculates expected material quantities from the Work Order's exploded stock BOM for the run's planned quantity. Theoretical output is calculated from net material consumption and the limiting BOM material, assuming full BOM yield; no process-specific yield factor has been approved or applied. The output balance accounts for good output, damage, recoverable by-products, waste, and WIP; quantities are added only when their stock UOM matches the finished product UOM. An incompatible UOM creates a blocking exception rather than an implicit conversion. The unexplained balance and percentage compare theoretical output with accounted output, while planned-versus-good output remains a separate measure. The engine reports transfer and consumption returns, remaining WIP, and output by Item, stock UOM, and classification. Every non-zero transfer, usage, output, or balance variance is reported without an assumed tolerance. Exceptions carry an owner, explanation, supporting attachment, resolution notes, and resolving user/time; a reconciliation cannot be submitted until every exception is resolved with evidence. No costing values or stock movements are generated by this calculation.

The focused suite now passes 51/51 tests on both local sites, including non-posting routing approval and source-link validation. Native Job Card generation was invoked with an empty operation list and returned without creating a Job Card. The existing TEST Work Order's BOM and Work Order have no operations or routing, so generating Job Cards for that Work Order would require approved operation data that is not currently available. No CSS Manufacturing Run or reconciliation record has been created and integrated operational acceptance has not been performed. The costing restriction remains unchanged: `MAT-STE-2026-00001` must remain Draft until separately authorized.

## Step 1 gap fixes (tested on a fresh Linux site)

- **Fresh-install fix:** `after_migrate` no longer drops the `CSS Organizational Unit` field from Production Plan, Work Order, Quality Action and Quality Inspection (a dict union replaced their field lists). Custom fields are now merged per DocType and a duplicate field name raises an error.
- **Downtime reasons:** `CSS Downtime Reason` is a drop-down master (category + reason) seeded with the operations meeting's list. Manufacturing Run downtime rows now link to it; a disabled or missing reason is rejected. Seeding is idempotent and never overwrites edits.
- **Repair timeline:** `CSS Maintenance Event` records `Broke Down At`, repair start and completion separately, computes minutes to start, repair minutes and total time out of service, and requires breakdown time, repair type and completion before a Breakdown or Repair event can be submitted. Preventive events are unaffected.
- **Loss tolerance:** `CSS Loss Tolerance` (submittable, evidence and approver required, no overlap in the same scope) sets the acceptable unexplained output per company, unit and/or product. The most specific tolerance in force applies. Within tolerance, the unexplained balance is not raised as an exception; above it, an exception states the measured and approved percentages. With no tolerance in force, behaviour is unchanged (every non-zero variance is reported). Other variances are never hidden by a tolerance.
- **Run performance:** each Manufacturing Run now stores availability, performance, quality, OEE, units per operator and per operator-hour, using the approved Machine Capacity Profile for that Workstation and product. These figures are informational: a missing profile or an odd quantity never blocks a run; a note explains what was skipped.
- `operations.calculate_production_flags` is deprecated (it can double-count losses); the reconciliation engine is the source of truth.

Tolerance values, capacity rates and approvers must come from CSS; none are supplied by the app.

## Current verification status

The latest full backup, `20261219_135021-cssgroup_localhost`, passed archive integrity checks and was restored into the isolated `restore-test.localhost` site without overwriting `cssgroup.localhost`. A full `bench migrate` on the Docker Desktop Windows bind mount stalled and did not complete. On both sites, app-scoped DocType synchronization for `css_group_core` and `after_migrate()` completed successfully; this does not verify migrations for other installed apps.

The routing-focused Bench module passed 51/51 tests on both sites before the Quality and Food Safety changes. The current QMS unit suite passes 10/10 tests on both sites in an initialized site context; `allow_tests` remains `False`, so this was not run through `bench run-tests`. The `CSS Quality Overview` report executes on both sites. Post-sync checks confirm seven Stock Ledger Entries, `MAT-STE-2026-00001` still Draft (`docstatus=0`), and no CSS Quality Specification, Batch Disposition, Food Safety Control Point, or Food Safety Monitoring records. No stock movements or QMS operational records were created.

## Quality and food safety (app-scoped sync verified; operational acceptance pending)

ERPNext `Quality Inspection` remains the source of truth for templates, readings, acceptance/rejection, and source-document links. CSS adds effective-dated, evidence-backed `CSS Quality Specification` records that map incoming, in-process, and finished-product stages to native ERPNext templates. A required incoming or finished-product stage also requires the corresponding native Item inspection flag. Controlled inspections must use the active specification and template, include evidence, and match the source document, item, batch, company, and organizational unit. Finished-product inspections may link to a Stock Entry or Delivery Note; the source row and Delivery Note warehouse scope are validated.

`CSS Quality Batch Disposition` records an authorized Release, Hold, or Reject decision against a submitted inspection, with evidence, an audit trail, and superseding decisions. A release requires an Accepted inspection; a rejection requires a Rejected inspection. Unresolved linked Quality Actions or food-safety deviations block release. Outbound Stock Entry use and Delivery Note delivery of batches with active specifications are gated on submitted releases. Native ERPNext inspection settings remain responsible for blocking purchase/delivery transactions that require an inspection.

`CSS Food Safety Control Point` stores effective-dated, evidence-backed hazard controls and user-approved numerical limits or qualitative acceptance criteria. No limit values or HACCP thresholds are supplied by the app. `CSS Food Safety Monitoring` evaluates numerical boundaries inclusively, records evidence and traceable context, and requires a linked Quality Action before a deviation can be submitted. Submitted control points, monitoring records, specifications, and dispositions are immutable; changes require an amendment or superseding decision.

The `CSS Quality Overview` Script Report summarizes inspection counts/rejection rates, food-safety deviations and unresolved actions, open Quality Actions, and held/rejected batches. Summary rows link to their underlying inspection, monitoring, disposition, and action records. The CSS Operations workspace includes links to these records and the report.

The five QMS DocTypes, custom fields, roles, hooks, report, and workspace links were synchronized on both sites with app-scoped sync and `after_migrate()`. Ten focused unit tests passed on both sites, and the report executed on both sites. `allow_tests` remains `False`. No quality templates, specifications, inspections, dispositions, control points, monitoring records, actions, or stock movements were created. Product specifications, inspection templates, hazard analysis, critical limits, and authorized approvers must come from CSS. Operational acceptance requires testing with actual approved configuration.

A scoped `CSS Batch Genealogy` Script Report has also been added. It traces submitted finished-batch production runs backward through consumed batch inputs to Purchase Receipt or Stock Entry sources, prevents cross-unit and unverified bundle traversal, and handles cyclic batch relationships. Its source and unit fields, report, workspace link, Batch scope field, and read permissions were synchronized on both sites. Four focused genealogy tests pass in initialized site context. Operational genealogy acceptance remains blocked because the live sites have no CSS Organizational Units and the seven existing Batches are unassigned; no batch assignments or stock movements were created.

The Quality Action integration links actions to both `Quality Inspection` and Food Safety Monitoring. The app also includes source-only validation helpers for repair duration, safety incident investigation escalation, and other operational calculations; these calculations do not create or submit operational records.

## Inventory replenishment calculations

The app now includes source-only EOQ, reorder-point, shortage and inventory-turnover calculations. These calculations use explicit inputs and do not create purchase orders or inventory movements. The focused module passes 27 tests on `cssgroup.localhost`.

## Maintenance and safety controls

`CSS Maintenance Event` provides submitted evidence-backed maintenance and repair chronology for ERPNext Assets, including date and meter thresholds, start/completion timestamps, diagnosis, work performed and spare-part notes. `CSS Safety Inspection` records PPE, first-aid and fire-extinguisher readiness with evidence and organizational-unit scope. `CSS Safety Incident` records severity, injury, downtime, linked maintenance, evidence, investigation and corrective action. Critical, high-severity, injury or downtime incidents require investigation and corrective-action evidence.

Spare Part Watch stock calculations are now limited to active Warehouses assigned to the watch's unit or explicitly shared with it in the same Company. Cross-company sharing, inaccessible-unit sharing, and a selected Warehouse outside that set are rejected; an unconfigured unit cannot produce a misleading zero-stock result. Material Requests derive Company and organizational unit from the selected watches and reject mixed-unit selections. The Warehouse form's "Shared with CSS Organizational Units" table is the explicit sharing configuration; CSS must still assign real warehouse/unit mappings before this feature is operational. No warehouse-sharing data or stock transactions were created for production. The focused and database-backed tests passed, CI run `51376248952` passed, and the post-merge run `51378580769` passed. The feature remains unconfigured pending approved real unit and Warehouse assignments.

The three DocTypes, roles, workspace links and organizational scope were synchronized on both local sites. Seven focused maintenance/safety tests pass on both sites. No Asset, maintenance event, safety inspection or safety incident records were created. Health, mental-wellbeing or employee-sensitive data is not collected by this implementation.

## Management operations overview

The `CSS Operations Overview` Script Report combines submitted manufacturing, reconciliation, quality, maintenance and safety records for a Company and optional organizational unit. It reports planned and good output, damage, reconciliation exceptions and unexplained loss, rejected quality inspections, open maintenance events, safety readiness failures and incident investigations. Detail rows link to their source documents.

The report and workspace link were synchronized on both local sites. Two focused report tests pass on both sites. Runtime execution currently returns no KPI rows because no CSS Organizational Units or submitted operational records exist on either live site; this is intentionally not represented as a successful operational acceptance result.

## Workforce and management reporting calculations

Source-only workforce performance calculations now reconcile good output, planned output, attendance, scheduled hours and actual hours. A management exception summary groups evidence-backed reconciliation exceptions by type and resolution status. These helpers do not create Employees, dashboards or submitted operational records. The focused module passes 29 tests.

## Energy and operating-cost calculations

Source-only calculations now derive energy cost, cost per output unit, kWh per output unit, kWh per operating hour and a material/labour/energy/maintenance operating-cost breakdown. These helpers do not create meters, energy readings, invoices or cost transactions. The focused module passes 31 tests.

## Migration recovery and isolated restore verification

## 100-percent release-candidate verification (2026-12-23)

The `release/100-percent-candidate` branch combines the larger operational implementation and the audit-remediation branch. It was merged from `origin/claude/step1-gap-fixes` and `origin/remediation/audit-pr-1`.

- Merge candidate commit: `ab4d206`.
- Python source parsing passed across 135 Python files.
- App asset build passed with `bench build --app css_group_core` and exit code 0.
- The baseline candidate passed **163/163 tests** on `cssgroup.localhost` and **163/163** on `restore-test.localhost`.
- After the permission changes, app-scoped sync and `after_migrate()` ran on `restore-test.localhost`; the complete app suite passed **163/163 tests** there again.
- The permission integration test uses real users, two Companies, separate unit trees, unit assignments and Company `User Permission` records. It verifies list, Link-picker and document-read boundaries across unit, company and unscoped users, role-authorized unit creation, and company-scoped record creation/denial.
- Legacy unit-permission migration, preservation of DocType-specific legacy permissions, idempotence and duplicate-assignment rejection pass focused tests.
- App-scoped synchronization and `after_migrate()` now complete on both sites. Each has all 36 scope fields, the access DocType and workspace link; `allow_tests` remains `False`.
- The updated real-user permission test has passed on both `cssgroup.localhost` and `restore-test.localhost`. Verification confirmed no temporary test Companies, units, access assignments or users remain.
- The recreated restore site was populated from the verified `20261219_135021-cssgroup_localhost` backup.
- Both sites retained 7 Stock Ledger Entries.
- `MAT-STE-2026-00001` remained Draft (`docstatus=0`) on both sites.
- `allow_tests` remained `False` on both sites.
- No production stock transaction was created. Integration test fixtures were removed/rolled back; no test Company or organizational units remain.

This evidence establishes source, app-scoped synchronization and asset-build progress. It does not establish full production acceptance. Full `bench migrate` still stalled on the Windows bind mount, so app-scoped synchronization was used. Full migration, broader permission matrices across every scoped DocType and API/report/export path, real stock fixtures, costing, approved factory data, HRMS, staging, recovery rehearsal and CSS operational acceptance remain outstanding.

On 2026-12-19, a full `bench migrate` against the Docker Desktop Windows bind mount stalled during DocType synchronization and did not complete. Subsequent app-scoped synchronization of `css_group_core` DocTypes and its `after_migrate()` hook completed with exit code `0` on both sites. This workaround does not constitute a successful full migration of the installed apps.

The latest backup, `20261219_135021-cssgroup_localhost`, was verified and restored into the separate `restore-test.localhost` site. The isolated site contains Frappe 16.66.0, ERPNext 16.64.0 and `css_group_core` 0.0.1, all CSS DocType tables, the original stock baseline and the focused test module.

Before routing approval was added, the focused module passed 42/42 on both `cssgroup.localhost` and `restore-test.localhost`. After routing changes, the focused suite passed 51/51 on each site. The current QMS-specific suite passes 10/10 on both sites. `bench list-apps` reports Frappe 16.66.0, ERPNext 16.64.0, and `css_group_core` 0.0.1 on both sites, all marked `UNVERSIONED`. Live valued manufacturing acceptance remains pending separate costing-policy approval and actual approved routing data.

`bench list-apps` currently labels Frappe, ERPNext, and `css_group_core` as `UNVERSIONED` in this checkout, despite the site containing all three installed apps. Source revision/version identity therefore remains an outstanding deployment-integrity issue.

## Local development

Install on a development site with:

```bash
bench --site cssgroup.localhost install-app css_group_core
bench --site cssgroup.localhost migrate
bench --site cssgroup.localhost set-config allow_tests true
bench --site cssgroup.localhost run-tests --app css_group_core
bench --site cssgroup.localhost set-config allow_tests false
```

No sample organizational records are created automatically. A System Manager should create the Group root and legal Company nodes from approved company data, then assign User Permissions to CSS Core users.

## CSS Group experience

The Frappe desk follows the CSS-RMS design (Inter, rounded frosted cards, tinted page, a solid coloured sidebar with an orange active marker, a coloured phone bottom bar, a split login page with the company logo and hero picture) but in **dark blue (`#14357a`) and white**, so staff can tell the two sites apart at a glance. The orange accent `#f97316` is kept. To recolour everything, change `--css-brand-primary` in `css_group_core/public/css/css_group_core.css` (and `--g` in `entry.css` for the phone page). The CSS-RMS application is a design reference, not a replacement for ERPNext or a second source of operational data.

The CSS Group app should present staff with responsive, task-focused pages while retaining ERPNext records, permissions, audit history, and transaction controls as the system of record. Native desk pages remain available for administration and specialist work. Avoid duplicating stock, production, employee, or approval data in a separate store.

The `CSS Operations` Frappe workspace includes entry points for planning, manufacturing, material, quality, food-safety, and equipment records, including the quality overview report. App-scoped synchronization loaded the workspace on both sites. The app-entry allow-list covers CSS Core, Production, Capacity, Reconciliation, Quality, Food Safety, Maintenance, and Safety roles, plus System Managers; the separate attendance-feed integration role is not a desk-app role.

Use Frappe's request, session, and permission handling for errors. Server validation should return clear, translated explanations; unexpected failures should remain in the site's error log rather than exposing stack traces to staff. Do not automatically retry a write: Frappe method calls commonly use POST even when a method reads data, so retry safety must be established per operation. Preserve native connection-loss and permission messages, and add contextual guidance only when it does not duplicate those messages.

## Steps 2 and 3 (tested on a fresh Linux site)

- **Integrity flags** on each run (late entry, future-dated, round figure, repeated figure, over capacity, hours exceed). Warnings only; they never block or edit a figure.
- **Hours-based maintenance due**: next due, hours remaining, status (OK / Due Soon / Overdue).
- **Spare Part Watch** with stock vs minimum vs next service, and a "Draft Material Request" list action (the request is left in draft).
- **Capacity ladder** (nameplate >= proven >= realistic) and achievable hours per day.
- **Substitution Approval** (submittable, approver must differ from preparer, no overlapping dates).
- **Safety checklist templates** feeding the Safety Inspection; critical "No" means Not Ready. **Fitness Check** is visible to the Safety Officer only.
- **Equipment register** fields and unique code (CSS-FM-MCH-001), item pack/market fields, **Energy Reading** (kWh per unit, cost per unit).
- **Attendance**: CSS Attendance Settings switch (CSS-RMS fingerprint / Production app / Both). RMS pushes rows to `css_group_core.attendance_store.import_rms_attendance`; the app never writes to RMS.
- **Offline entry**: phone page at `/css-entry` (works after first online open), inbox doctype, supervisor review. Device time is sent in UTC.
- **Overview report**: average OEE, downtime hours, flagged runs, downtime by category.
- `.github/workflows/tests.yml` runs on push and pull request. GitHub CI has passed the asset build, baseline upgrade migration, clean-site installation and app test suite (runs `51376248952` and `51378580769`).

- **Offline entries apply themselves**: a supervisor's "Applied" writes downtime onto a draft run (reason, minutes, run code) or attendance onto the attendance records. Incomplete entries stay pending with a plain reason. Output and notes are reviewed by hand.
- **Unapproved substitutes are blocked** on Stock Entries issued to a Work Order; approved ones are listed on the run (Substitute Materials Used).
- Energy Reading and Spare Part Watch are now limited by organizational unit like the other records.
- `test_scenario.py` tells one shift end to end (offline downtime applied, availability and OEE, flags, tolerance); it uses made-up figures and switches off only the ERPNext-owned checks.
- `deploy/`: `backup.sh`, `restore_test.sh` (restores the newest backup into a throw-away site and drops it; tried once on the test site) and `STAGING.md`.

- **RMS attendance link**: Attendance Settings holds the address and a revocable read-only token; the app reads RMS hourly (and on demand). RMS needs a small read-only endpoint first: see [docs/RMS_INTEGRATION_TOKEN.md](docs/RMS_INTEGRATION_TOKEN.md). Not yet run against the real RMS.
- **RMS attendance feed** (the older push script): `integrations/rms_attendance_push.js` (read-only on RMS, token-authenticated, least-privilege `CSS Attendance Feed` role, idempotent). Tested against a running site with made-up rows; it has not been pointed at the real RMS database or run on the RMS host.

Still to do: connect and schedule the feed on the RMS host, the real contact email (placeholder remains), a real staging server, and a full run with CSS's own workstations, recipes and capacity figures.

## Starter data, editing and reset

Units, warehouse owners, quality limits, machine rates, approvers and recipes are not supplied yet, so the app ships editable
`STARTER` placeholders plus a practice run through the real chain. Admin can change or replace any of them at any time and can
remove the unused ones with one button. See [docs/STARTER_DATA_AND_RESET.md](docs/STARTER_DATA_AND_RESET.md).

## Guided tour, written guides and the Help assistant

* **First-time tour.** Everyone who signs in sees a short spotlight tour once. Administrators get an administrator tour,
  everyone else a user tour. It can be repeated any time from the **Help** button (bottom right).
* **Written guides in plain words.** [Administrator guide](docs/ADMIN_GUIDE.md) and [User guide](docs/USER_GUIDE.md), also inside the app
  (**CSS Guide**). Both are generated from `css_group_core/help_content.json`, which also feeds the tour and the assistant, so they cannot
  disagree. After editing that file run `bench --site <site> execute css_group_core.help_center.render_guides`; a test fails if the
  guides are out of date.
* **Assistant.** Works with no setup from the built-in guide. An administrator can switch on AI mode in **CSS Assistant Settings**
  (API key stored encrypted). Whether someone is an administrator is decided on the server. Jobs (load or remove starter data,
  change the attendance source, add or switch off a downtime reason) are only proposed; they run after a Confirm click and the server
  checks the role again.
* **Sign in pages.** `/css-user-login` for staff (never links to the administrator page) and `/css-admin-login` for administrators.
  After the administrator signs in they choose "Myself" or any enrolled person to act as (Frappe's recorded impersonation: a reason is logged
  and the person is notified). The list of people is only built for a signed-in administrator, never on a public page.

## Current status (2026-12-31)

**Built and tested on the test site (all merged, `tests` check green):**
organizational units and access scoping; production calendar, shift patterns, capacity profiles and plans; manufacturing runs and
reconciliation; downtime and offline phone entry with supervisor review; quality, food safety, maintenance and safety records;
loss tolerance and substitution approval; reports and home-page KPI cards; the RMS attendance feed (push) with an admin source switch;
labelled starter data with a practice run through the real ERPNext chain; guided tour, written guides, Help assistant; role-based sign-in pages;
configurable approval rules with delegation, escalation and frozen (fingerprinted) plan snapshots (no rules are preconfigured; CSS must supply its approval policy);
the Management Dashboard (every figure opens its records); history of machine rates, loss tolerances, quality specifications and the organisation chart; a change log of other settings;
reorder and stock-turnover, overtime, staffing and cost-per-unit reports; one report status; the pre-shift ready check (compulsory only when switched on); a read-only independent auditor role;
company setup in naira with an accounts-and-stock readiness checklist; the RMS attendance pull (read only, token based); and a Release Readiness Checklist (CSS Administration) that lists every go-live condition with an owner, evidence and a pass rule.

**Editable proposals:** the approval policy (CSS Policy Settings), the dashboard KPI definitions and targets (CSS KPI Definition) and the CSS-RMS link settings (Attendance Settings) arrive pre-filled with proposed defaults that administrators edit; they are never overwritten by updates.

**Placeholder, not real CSS data:** everything loaded by Starter Setup is labelled STARTER. The practice run proves the chain works;
it is not a real CSS production run.

**Not done:**
* No live deployment and no staging server; the RMS attendance link has not been run against the real RMS database.
* Real CSS data: units and warehouse owners, approvers, quality limits, machine rates and recipes.
* Real approval policy (who approves what) is not configured. CI already installs a fresh site and upgrades one from an earlier release commit; the same checks have not been rehearsed on CSS's own server. Organization changes are now recorded with an as-of view; other configuration (rates, limits) is still changed by cancel and amend, not by effective-dated revisions.
* The Management Dashboard exists; its KPI definitions are working definitions that still need CSS sign-off.
* The contact email is still a placeholder.

No percentage of completion is claimed: none has been measured against a written requirements list.
