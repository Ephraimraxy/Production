# CSS Group Core

CSS Group Core adds the organizational hierarchy and scoped access foundation for CSS Group's ERPNext site.

## Current model

`CSS Organizational Unit` represents a Group, a linked ERPNext Company, a Factory, a Department, a Production Unit, or a Production Line. Each non-Group unit is linked to its legal Company. Parent types and company consistency are validated on the server.

ERPNext `Company`, `Asset`, and `Workstation` records remain the source of truth for legal entities and equipment. This app does not duplicate stock, manufacturing, accounting, or machine records. Workstation job capacity is not treated as an hourly throughput figure.

## Production routing and approvals (migrated; operational validation pending)

`CSS Production Routing Approval` provides an evidence-backed, effective-dated approval record for an ERPNext Routing, Company, and production unit. Approval requires explicit, uniquely sequenced operations, Workstations assigned to the same unit, positive operation times and batch sizes, and attached process evidence with a recorded decision. Overlapping approvals are rejected, submitted approvals are immutable, and an approved Routing cannot be edited in place.

CSS Production Plan submission now requires the selected BOM's Routing to have exactly one submitted approval covering the plan's full date range. The approved reference is retained on the plan and generated Work Order. Work Order operations are checked against the BOM and approved Routing; Job Cards must refer to the matching Work Order operation and Workstation. Manufacturing Runs recheck the plan, approval, and Work Order link.

This is a validation layer, not a factory procedure or routing dataset. Both migrated sites currently have only a generic `Assembly` Operation and no Routing, Workstation, or approved operation rows. No production process, workstation, rate, or approval has been invented, and no records or stock movements were created. The manufacturing workflow remains blocked until CSS supplies and approves actual process data.

The CSS Operations workspace now links to the native Operation, Workstation Type, Workstation, and Routing masters, plus the CSS routing approval record. Routing forms filter Workstations by the selected organizational unit and provide early sequence, operation-time, and batch-size checks; server-side approval validation remains authoritative. Workstation forms distinguish parallel Job Capacity from hourly throughput. Capacity profiles and approval forms provide evidence and approval guidance.

Blank CSV templates generated from ERPNext Data Import metadata are available for [Workstations](./css_group_core/public/files/factory_configuration_templates/workstations.csv), [Routings and operations](./css_group_core/public/files/factory_configuration_templates/routings.csv), [Machine Capacity Profiles](./css_group_core/public/files/factory_configuration_templates/machine_capacity_profiles.csv), and [Routing Approvals](./css_group_core/public/files/factory_configuration_templates/routing_approvals.csv). They contain no sample operations, production rates, companies, units, or approvals. Populate them only from CSS-approved source information. Workstations and routings must reference existing ERPNext master records and an organizational unit; routing operations must use actual operation sequence, workstation, time, and batch-size data. Capacity profiles require supported output/labour rates and attached validation evidence. Routing approvals require attached process evidence and an approval decision, then must be submitted by an authorized approver. A CSV import creates records; it does not itself constitute approval.

## Access control

The app creates `CSS Core Manager` and `CSS Core User` roles. Native ERPNext role permissions still apply; CSS Core adds an organizational scope boundary using User Permissions on `CSS Organizational Unit` or `Company`. A unit assignment includes that unit and its descendants unless `hide_descendants` is set. System Managers retain their normal ERPNext access.

After migration, CSS Core adds a `CSS Organizational Unit` link to Asset, Asset Maintenance, Asset Maintenance Log, Asset Repair, BOM, CSS Production Calendar, Job Card, Maintenance Schedule, Maintenance Visit, Material Request, Production Plan, Quality Action, Quality Inspection, Stock Entry, Stock Reconciliation, Warehouse, Work Order, and Workstation. Lists and document access are filtered by that link. For non-System Managers, new or changed records must have an active non-Group unit within the user's scope; linked scoped records must also be assigned and accessible. Some linked records inherit their unit automatically. Only a System Manager can reassign an existing record.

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

## Current verification status

The latest full backup, `20261219_135021-cssgroup_localhost`, passed archive integrity checks and was restored into the isolated `restore-test.localhost` site without overwriting `cssgroup.localhost`. Migration against the original site was recovered by running Frappe from a container-local source copy rather than the Docker Desktop Windows bind mount; the migration command returned exit code `0`.

The focused Bench module passes 51/51 tests on both `cssgroup.localhost` and `restore-test.localhost`; test mode was reset to `False` on each site. A full-app run is not currently a reliable substitute: the first attempt exposed test-fixture errors that were fixed, then ERPNext's test-data bootstrap failed on the existing `2026-2027` Fiscal Year. The focused module avoids that unrelated bootstrap failure. A read-only invariant query after migration and testing confirmed, on both sites, 7 Stock Ledger Entries, 0 CSS Production Routing Approvals, 0 Routings, 0 Workstations, 0 Job Cards, 0 CSS Manufacturing Runs, 0 CSS Production Reconciliations, and `MAT-STE-2026-00001` at Draft (`docstatus=0`). No production records or stock movements were created.

## Quality traceability, maintenance and safety foundation

ERPNext `Quality Inspection` remains the source of truth for inspection templates, readings, acceptance/rejection and source-document links. CSS adds a `CSS Quality Inspection` link to native `Quality Action`; the existing scoped-document hooks inherit and validate the organizational unit from that inspection, including linked-record scope and company checks. The field was migrated on both sites. An in-memory test verifies scope inheritance; no inspection or corrective-action record was created.

Approved product specifications and a designated quality authority are still dependencies. The site has zero Quality Inspection Templates, Quality Inspections, Quality Actions, and Items marked for inspection before purchase or delivery. Stock Settings currently stop transactions when a required inspection is unsubmitted and disallow making the inspection after purchase/delivery, but no TEST Item is configured to invoke that control. No quality limits or operational inspection results have been invented. The app also includes source-only validation helpers for quality acceptance/release limits, repair start/completion duration, and safety incident investigation escalation; these calculations do not create or submit operational records.

## Inventory replenishment calculations

The app now includes source-only EOQ, reorder-point, shortage and inventory-turnover calculations. These calculations use explicit inputs and do not create purchase orders or inventory movements. The focused module passes 27 tests on `cssgroup.localhost`.

## Workforce and management reporting calculations

Source-only workforce performance calculations now reconcile good output, planned output, attendance, scheduled hours and actual hours. A management exception summary groups evidence-backed reconciliation exceptions by type and resolution status. These helpers do not create Employees, dashboards or submitted operational records. The focused module passes 29 tests.

## Energy and operating-cost calculations

Source-only calculations now derive energy cost, cost per output unit, kWh per output unit, kWh per operating hour and a material/labour/energy/maintenance operating-cost breakdown. These helpers do not create meters, energy readings, invoices or cost transactions. The focused module passes 31 tests.

## Migration recovery and isolated restore verification

On 2026-12-19, migration was recovered by running Frappe directly from a container-local source copy, avoiding the Docker Desktop Windows bind-mount for app/controller reads and migration state. The migration returned exit code `0`, completed DocType synchronization and orphan-cleanup stages, and loaded `css_group_core` hooks successfully.

The latest backup, `20261219_135021-cssgroup_localhost`, was verified and restored into the separate `restore-test.localhost` site. The isolated site contains Frappe 16.66.0, ERPNext 16.64.0 and `css_group_core` 0.0.1, all CSS DocType tables, the original stock baseline and the focused test module.

Before routing approval was added, the focused module passed 42/42 on both `cssgroup.localhost` and `restore-test.localhost`. The routing changes were then migrated from a container-local source copy with confirmed exit code `0` on both sites, and the post-migration focused suite passed 51/51 on each. `bench list-apps` reports Frappe 16.66.0, ERPNext 16.64.0, and `css_group_core` 0.0.1 on both sites, all marked `UNVERSIONED`. Live valued manufacturing acceptance remains pending separate costing-policy approval and actual approved routing data.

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

The Frappe desk now uses the [CSS Group badge from CSS-RMS](https://github.com/burstbrainconcepts/CSS-RMS/blob/11035cf672f9e613d663dc66f3a44b57177e0df5/rms_frontend/public/CSS_Badge.svg) and its visual palette as a brand reference: dark green `#206e33`, orange accent `#f97316`, light backgrounds, dark text, and an Inter-first system font stack. The CSS-RMS application is a design reference, not a replacement for ERPNext or a second source of operational data.

The CSS Group app should present staff with responsive, task-focused pages while retaining ERPNext records, permissions, audit history, and transaction controls as the system of record. Native desk pages remain available for administration and specialist work. Avoid duplicating stock, production, employee, or approval data in a separate store.

The `CSS Operations` Frappe workspace is the staff entry point for the currently implemented planning, manufacturing, material, quality, and equipment records. It contains permission-checked links only; it does not display invented operational metrics or imply that unbuilt workflows are complete. The app entry and workspace are restricted to CSS Core users, CSS Core managers, and System Managers.

Use Frappe's request, session, and permission handling for errors. Server validation should return clear, translated explanations; unexpected failures should remain in the site's error log rather than exposing stack traces to staff. Do not automatically retry a write: Frappe method calls commonly use POST even when a method reads data, so retry safety must be established per operation. Preserve native connection-loss and permission messages, and add contextual guidance only when it does not duplicate those messages.
