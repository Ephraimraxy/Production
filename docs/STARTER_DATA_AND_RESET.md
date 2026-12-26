# Starter data, editing and reset

CSS has not yet supplied its units, warehouse owners, quality limits, machine rates, approvers or recipes.
Rather than wait, the app ships a **starter pack**: placeholder records for every one of them, so the whole
system works on day one. This is the same way CSS-RMS began: mock departments and approvers first, then
the administrator renamed and replaced them while people were already using it.

Nothing in the starter pack is a measured or approved CSS figure. Every record is named `STARTER ...` or
carries the note *"STARTER placeholder, not a measured or approved figure"*. Every one can be changed at any
time by an administrator. Real data goes over the top; nothing has to be rebuilt.

## Load it (three ways, same result)

1. **On screen:** open **CSS Group Operations**, then **CSS Starter Setup**, then **Load starter data**.
2. **Command line:** `bench --site <site> execute css_group_core.starter_setup.load_starter_data --kwargs '{"company": "<Company name>"}'`
3. **Automatically on every migrate:** add `"css_load_starter_data": 1` to the site's `site_config.json`.

Loading is **safe to repeat**. It only adds what is missing and never overwrites an edit. The Company must already
exist (ERPNext setup creates it). Only a System Manager or CSS Core Manager can load.

Then press **Build a practice run** (or `...starter_setup.load_demo_run`) to create one run through the real chain: stock
in, calendar, approved plan, ERPNext plan, Work Order, Job Card, stock entries and a CSS Manufacturing Run with
traced output. Use it to try the phone page, downtime reasons, the reports and the KPI cards.

## What the starter pack contains, and where to change it

| Gap | Starter placeholder | Change it here |
|---|---|---|
| Units and structure | CSS Group, CSS Group Company, Food Packaging and Processing, Feed Mill, FPP Packaging, FPP Processing, Feed Mill Production | **CSS Organizational Unit**: rename, add, move, switch off. A structural edit asks for a reason and is versioned. Unit types are **CSS Organizational Unit Type**. |
| Who owns which warehouse | Raw Materials and Finished Goods warehouses for FPP and the Feed Mill, each owned by a production unit | **Warehouse**, field *CSS Organizational Unit*. Share one with other units in *Shared with CSS Organizational Units*. |
| Products and recipes | Placeholder raw material and finished product per factory, a recipe (102 kg in per 100 kg out), a routing and its approval | **Item**, **BOM**, **Routing**, **CSS Production Routing Approval**. |
| Machine rates and capacity | One machine per factory (100 and 500 kg per hour, 85 % availability, 4 operators) | **CSS Machine Capacity Profile** (submitted: Cancel, then Amend), **Workstation**. |
| Loss tolerance | 2 % company-wide, admin-approved | **CSS Loss Tolerance**. Add a narrower one for a unit or an item; the most specific wins. |
| Quality limits | Two placeholder check lists and one specification per factory | **Quality Inspection Template**, **CSS Quality Specification**. |
| Shifts | Day, Evening, Night for each production unit, 4 operators each | **CSS Production Shift Pattern**. |
| Safety and wellness | A six-question PPE and wellness checklist | **CSS Safety Checklist Template**: add, edit and reorder questions freely. |
| Downtime reasons | The drop-down list (power, breakdown, material, and so on) | **CSS Downtime Reason**: add, rename, switch off. Never deleted once used. |
| Attendance source | *Both (Compare)* | **CSS Attendance Settings**: switch any time. |
| Approvers | The Administrator holds every CSS role, so nothing is blocked | See "Naming real approvers" below. |

## Editing at any time

* **Draft records** (units, items, warehouses, shifts, checklists, reasons): open and edit. Done.
* **Submitted records** (machine rates, loss tolerance, quality specifications, routing approvals, recipes):
  these are locked on purpose so history is trustworthy. Open the record, **Cancel**, then **Amend**, change the value, and
  submit again. The old version stays visible in the history.
* **Rename a unit or an item:** use the rename option in the form menu (the three dots); everything linked follows.
* **Switch something off instead of deleting it:** untick *Is Active* or tick *Disabled*. It disappears from the drop-downs and
  keeps its history.

## Naming real approvers

1. Create each person under **User**; give them the roles they need (for example *CSS Production Approver*,
   *CSS Capacity Approver*, *CSS Quality Approver*, *CSS Safety Approver*).
2. Under **CSS Organizational Unit Access**, give the person the unit(s) they work in.
3. On a loss tolerance, quality specification or substitution approval, the **approved by** field names that person. The
   rule is enforced: the person who prepared a record cannot approve it, and only the named approver can submit it.
4. When the real approvers are in place, remove the CSS roles from the Administrator account so it is back to a break-glass account.

## Reset

* **Remove unused starter data** (button on CSS Starter Setup, or `bench --site <site> execute css_group_core.starter_setup.remove_starter_data`):
  removes only the `STARTER` records that nothing uses yet. A record already used by real work is **kept and listed with the
  reason**; an item, warehouse or machine that has stock history is **switched off** rather than erased. Real records
  are never touched. Loading again switches those back on.
* **Stock history cannot be erased** once posted, by design (it is the audit trail). The practice run's stock
  movements are cancelled, which reverses them in the stock ledger.
* **Full site reset** (everything, including real data, so use only on a test site): take a backup first with
  `deploy/backup.sh`, then `bench --site <site> reinstall --yes` and `bench --site <site> migrate`. To go back,
  restore with the steps in `deploy/restore_test.sh` and `deploy/STAGING.md`.

## Going live: replace the placeholders in this order

1. Units and warehouse ownership (so people only see their own area).
2. Real users and approvers.
3. Real products and recipes.
4. Machine rates and shift patterns, then loss tolerance.
5. Quality limits and the safety checklist wording.
6. Remove the starter data nothing uses any more.

Until a placeholder is replaced the system still works, and every record that came from the starter pack is
recognisable as such.
