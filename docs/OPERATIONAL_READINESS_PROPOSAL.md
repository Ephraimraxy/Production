# CSS Operations: operational-readiness proposal

**Status:** Draft recommendation; not approved CSS policy and not applied to any site  
**Update (2026-12-28):** later work added a labelled starter-data pack so the system can run before CSS supplies real figures (see `docs/STARTER_DATA_AND_RESET.md`). The inventory below is an earlier snapshot of the test site and the gaps it lists for real CSS data (unit and warehouse ownership, approvers, quality limits, machine rates, recipes) are still open  
**Updated:** 2026-12-24

This proposal is based on records previously inspected in the local Docker bench sites `cssgroup.localhost` and `restore-test.localhost`. These are not verified as production sites. No external live ERPNext environment was accessed. The local Docker bench is available in this development session, but this implementation work did not revalidate the operational inventory or confirm the schema state on `cssgroup.localhost`.

The selected target is `cssgroup.localhost` (local development). The actual facility/unit roster and Warehouse ownership/sharing remain unknown, so no organizational units or mappings have been created.

## Verified local inventory

Both sites currently show:

- One legal Company: `CSS Group`.
- No `CSS Organizational Unit` records.
- Eight Warehouses, all belonging to `CSS Group`.
- No Warehouse has a CSS organizational-unit assignment.
- No submitted Stock Entry or Purchase Receipt.
- Seven Stock Ledger Entries; `MAT-STE-2026-00001` is Draft (`docstatus=0`).
- `allow_tests=False`.

Warehouse records:

| Warehouse | Observed state | Proposed treatment (not applied) |
|---|---|---|
| `All Warehouses - CSS` | Group Warehouse | Keep as a tree parent; never include as a stock location. |
| `Stores - CSS` | Active leaf Warehouse | Candidate central-stores location. Assign only after the actual owner unit is identified; share explicitly with approved units in the same Company. |
| `Finished Goods - CSS` | Active leaf Warehouse | Candidate finished-goods location. Assign to the verified factory/unit; do not assume company-wide availability. |
| `Work In Progress - CSS` | Active leaf Warehouse | Candidate WIP location. Assign to the actual production unit only after the factory structure is confirmed. |
| `Goods In Transit - CSS` | Active leaf; Warehouse Type `Transit` | Keep distinct from physical stores. Proposed conservative default is to exclude it from Spare Part Watch availability until CSS approves how transit stock is handled. The current stock-scope code does not yet exclude Transit by type. |
| `TEST Finished Goods - CSS` | Active leaf, separate from the main Warehouse tree | Treat as test data; do not map for operations. |
| `TEST Raw Materials - CSS` | Active leaf, separate from the main Warehouse tree; seven item bins total 100 actual quantity | The user says this may be valid stock. Preserve it and reconcile its source/physical location before operational use; the `TEST` name alone is not proof that it is disposable. Do not delete, write off, or reclassify it without an authorized stock reconciliation. |
| `TEST Work In Progress - CSS` | Active leaf, separate from the main Warehouse tree | Treat as test data; do not map for operations. |

The earlier site inspection reported that `cssgroup.localhost` had the organizational-unit Warehouse field but not the newer shared-units child-table field, while `restore-test.localhost` had both. Later repository notes report app-scoped synchronization on both sites. Since the Docker engine is unavailable for a fresh read-only check, the current `cssgroup.localhost` schema is **unverified**. Do not configure Warehouse sharing until the site is reachable, migrated, and the field is verified.

## Fill-in information needed for real configuration

The following is an intake checklist, **not an ERPNext import file**. Fill it from CSS-approved records; leave unknowns blank. Do not treat warehouse names or `TEST` prefixes as proof of ownership or stock status.

| Existing Warehouse | Physical site/location | Responsible organizational unit | Shared recipient units | Stock verified by / date | Approved for operational use? |
|---|---|---|---|---|---|
| `Stores - CSS` |  |  |  |  |  |
| `Finished Goods - CSS` |  |  |  |  |  |
| `Work In Progress - CSS` |  |  |  |  |  |
| `Goods In Transit - CSS` |  |  |  |  |  |
| `TEST Finished Goods - CSS` |  |  |  |  |  |
| `TEST Raw Materials - CSS` |  |  |  |  |  |
| `TEST Work In Progress - CSS` |  |  |  |  |  |

| Unit type (Group / Company / Factory / Department / Production Unit / Production Line) | Exact CSS name | Parent unit | Legal Company | Authoritative source / approving owner |
|---|---|---|---|---|
|  |  |  |  |  |

## Proposed organizational model

Use the app's hierarchy only for real CSS entities:

1. Group node for the actual CSS group.
2. One Company node linked to the existing legal Company `CSS Group`.
3. Factory nodes only for physical facilities confirmed by CSS.
4. Departments, production units and production lines only where CSS's real organization uses them.

Do not create a placeholder such as “Main Factory” or infer factories from Warehouse names. There are currently no organizational units to map to.

## Proposed warehouse and inventory controls

- Every operational Warehouse should have exactly one responsible CSS unit in its legal Company.
- A unit's stock view should include its own active Warehouses and only explicitly shared active Warehouses in that same Company.
- Treat central-store sharing as an explicit grant to named recipient units, not an implicit company-wide rule.
- Do not map any `TEST ...` Warehouse into operational availability until its contents and physical ownership are verified. Preserve potentially valid balances; the `TEST` prefix is not authorization to delete or ignore stock.
- Keep Transit, WIP and Finished Goods distinct in reporting. Before enabling their Spare Part Watch contribution, CSS should approve availability rules for each type; the current code only checks unit assignment/sharing and active status.
- Verify the 100-unit balance's physical quantity, source and ownership before operational use; preserve it unless an authorized ERPNext reconciliation establishes a correction. Never “clean up” stock by deleting records or submitting a zero-value movement.

## Proposed operating gates

These are recommended gates for a future CSS approval, not live configuration:

1. **Stock receipt:** accept and release material according to an approved item/category quality specification and authorized disposition. Do not invent inspection limits.
2. **Manufacture receipt:** require an authorized finished-product disposition before product is treated as released.
3. **Transfers:** preserve item, batch and source/destination traceability; CSS Quality must define whether release is retained or rechecked for each transfer type.
4. **Returns:** quarantine or otherwise hold returned goods until an authorized disposition. The actual hold location and disposition process must be selected by CSS.
5. **WIP, scrap and by-products:** define item classification, allowed Stock Entry purposes, traceability and approval before enabling these flows.
6. **Approvals:** separate execution from quality disposition, routing approval and stock reconciliation where CSS policy requires it.
7. **Production parameters:** use signed/approved BOMs, routings, capacity, labor/machine rates, yield/loss formulas and costing. No values are inferred by this proposal.
8. **Operational readiness:** rehearse backup/restore and migration on staging, then complete role, report, API and movement-boundary acceptance before live rollout.

## Decisions and source records required before actual mappings

CSS Operations should provide or validate:

- Names and legal Companies for every real factory/site.
- The real factory → department → production-unit/line hierarchy to represent.
- For each Warehouse: responsible factory/unit, whether it is central, and the exact recipient units allowed to share it.
- Whether `Goods In Transit - CSS` can count as available inventory for a spare-part decision.
- The user has identified the 100-unit `TEST Raw Materials` balance as potentially valid: preserve and reconcile it before use; do not treat it as disposable test data.
- Quality disposition rules for receipts, finished output, transfers, returns, WIP, scrap and by-products.
- Approved quality limits/specifications, safety rules, routing, capacity, labor/machine rates, yield/loss formulas, costing and approval authorities.
- Named owners for approving the above and an authorized staging/production rollout window.

## Current go-live position

**Not ready for live stock operations.** The earlier site inventory found no organizational-unit tree or warehouse mappings. Current site records and the latest share-field migration were not rechecked during this implementation. Operational policy/data has not been supplied or approved. The 100-unit balance is being preserved pending reconciliation. No mappings, stock movements, or costing transactions were created during this inventory.

## Operational-readiness implementation status

The local feature branch adds an integrity-checked configuration snapshot to each newly approved CSS Production Plan and ties manufacturing runs and linked ERPNext production documents to that snapshot. Older submitted plans are deliberately not reconstructed from current settings: they must be cancelled and amended before they can be used for new production runs.

The branch also adds configurable approval rules, scoped delegations, approval requests, reasoned decisions, and hourly escalation. No rules or delegations are seeded or activated; CSS must configure approver roles, users, scopes, and escalation policy. Eleven focused Frappe tests pass, targeted DocType reload verified the new tables and source links, and GitHub CI passed asset build, fresh-site setup, previous-release upgrade migration, and the full app test suite. The local `bench migrate` on `css-test.localhost` did not finish because it stalled in orphan-DocType cleanup. A configured approver click-through and CSS policy/data acceptance are still required before use. This is not a production approval policy or external staging acceptance.

Earlier administrative configuration work adds managed organizational-unit types and parent rules, a role-restricted CSS Administration workspace, change reasons and Version-history tracking for structural edits, and a preview of descendant, operational-record, access-grant, and warehouse-share impact. These are configuration tools, not an asserted CSS organization. Effective-dated organizational-tree snapshots remain future work.
