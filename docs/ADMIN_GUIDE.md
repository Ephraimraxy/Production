# CSS Production Suite: Administrator guide

Written in plain words. Everything here is also inside the app: press **Help** at the bottom right of any page.
This file is generated from `css_group_core/help_content.json`; edit that file, not this one.

## Words you will see

* **Run**: One shift on one machine, with what was planned, made, lost and why.
* **Downtime**: Time a machine was stopped when it should have been working. Always recorded with a reason from a drop-down.
* **OEE**: A single score for how well a machine was used: how long it ran, how fast it ran, and how much of what it made was good. 100 percent is perfect.
* **Loss tolerance**: How much material the factory accepts losing in normal work, as a percentage. Losses above it are flagged.
* **Reconciliation**: Checking that what went in equals what came out plus what is explained as waste.
* **Unit**: A place in the company tree, such as a factory or a production line. People only see the units they have been given.
* **Approver**: The named person who signs off a limit, a rate or a substitution. They must be someone other than the person who prepared it.
* **Starter data**: Placeholder records that make the system work before the real figures are known. Everything is labelled STARTER and can be edited or removed.

## The tour

1. **Your home page**. Operations is the home page for everyone. As administrator you can open every group on it and decide what each person sees.
2. **The numbers at a glance**. These cards show overdue maintenance, runs with warnings and downtime hours. Click one to see the records behind it.
3. **Starter data**. Start here on a new site. Starter Setup fills in placeholder units, machines, limits and a practice run so the system works today. Every placeholder can be edited or removed.
4. **Company structure and who sees what**. Organizational Unit Access gives each person the units they work in. Units form your company tree: group, company, factory, production unit. People only see records from their units.
5. **Loss tolerance**. Loss Tolerance is the percentage of material the factory accepts losing. Losses above it are flagged. Only administrators set it. To change a locked record, cancel and amend it.
6. **Machine rates**. Machine Capacity Profile says how fast each machine runs, how available it is and how many operators it needs. Plans and efficiency scores use it.
7. **Shift patterns**. Production Shift Pattern sets the start and end of each shift for a unit. Plans use these to build the schedule.
8. **Planning**. Production Plan turns demand into scheduled runs on the shifts and machines you set up above.
9. **Downtime reasons**. Downtime Reason is the drop-down people pick from when a machine stops. Add reasons, or switch one off without losing its history.
10. **Quality limits**. Quality Specification lists the inspections each product must pass, using inspection templates that hold the limits.
11. **Reviewing phone entries**. Entries from the phone page land in Offline Entry. Review them, apply the good ones to the run or attendance, and reject wrong ones with a reason.
12. **Attendance source**. Attendance Settings chooses where attendance comes from: the RMS fingerprint feed, this app, or both compared. You can switch it at any time.
13. **Maintenance**. Maintenance Schedule sets how often each machine is serviced, by date or running hours. Overdue items show on the home page.
14. **Reports**. Reports answer the common questions: downtime by reason, maintenance due, and how each run performed. You see all units. Managers also get a Management Dashboard with trends and a needs-attention list.
15. **Approval rules**. Approval Workflow Rules say who must approve each kind of record, for which company or unit, and for which dates. Nothing is switched on until you create a rule. You can also set an escalation role and how many hours to wait.
16. **Covering for an absent approver**. Approval Delegations name a replacement for an approver for a set period, with a reason. The replacement can then decide in their place, and the record shows who covered for whom.
17. **Approval requests**. Approval Requests lists every request with its status: pending, escalated, approved or rejected, and who is responsible now. Overdue ones move up automatically.
18. **The assistant**. Assistant Settings switches the assistant and its AI mode on or off, sets the hourly limit and lets you add notes about how your company works. Jobs it proposes always wait for your Confirm.
19. **The written guide**. Guide holds the full administrator guide in plain words, searchable, with a Show me button on every topic.
20. **Help is always here**. Press Help at the bottom of any page to ask the assistant a question, read the full administrator guide or take this tour again.

## How to do things

### Finding your way around

CSS Operations is the home page. The left menu lists everything you can open; the cards on the home page group the same tools by job.

1. Open CSS Operations from the left menu. It is the first item.
2. Find your tool in its group: Planning and Capacity, Production Execution, Materials and Quality, Equipment and Maintenance, Quality and Food Safety, Safety Management.
3. Press Search at the top of the left menu and type any name to jump straight to it.
4. If you cannot see something you expect, you probably have not been given access to that unit yet. Ask your administrator.

Where: `/app/css-operations`

### Entering data from a phone, even with no signal

The Phone Entry page lets supervisors record downtime and attendance on a phone. Entries are saved on the phone and sent automatically when there is signal.

1. Open the address of your site followed by /css-entry on the phone and sign in once while you have signal.
2. Add it to the home screen so it opens like an app.
3. Choose what you are recording, pick the reason or person from the drop-down, enter the time or minutes, and press Save.
4. No signal? Keep working. The entry waits in the list on the phone and is sent when the phone is back online.
5. A supervisor reviews the entries later. Anything refused stays in the list with a short reason, and you can remove it.

Where: `/css-entry`

### Recording downtime

Every machine stop is recorded with a reason from a fixed list, the minutes lost, and a short note. The list is set by the administrator.

1. Open Phone Entry and choose Downtime.
2. Pick the run (the shift and machine), then the reason from the drop-down.
3. Enter the minutes lost and, if useful, a short note.
4. Save. A supervisor reviews it and it is added to the run, which updates the availability and OEE figures.
5. If the right reason is missing, ask the administrator to add it. Do not use a wrong one.

Where: `/css-entry`

### Reading a production run

A run shows one shift on one machine: planned versus made, good versus damaged, downtime and the OEE score.

1. Open CSS Manufacturing Run from the home page.
2. Open a run. The top shows the shift, machine and people.
3. Look at Availability, Performance and Quality. Multiplied together they give OEE.
4. Integrity flags are warnings, for example a round-figure output that deserves a second look. They do not block anything.
5. Downtime events list every stop with its reason.

Where: `/app/css-manufacturing-run`

### Reports and the numbers on the home page

Three reports answer the common questions: where time is being lost, what maintenance is due, and how each run performed.

1. Open Reports in the left menu.
2. CSS Downtime Analysis shows hours lost by reason and category. Choose a date range and, if you wish, a unit.
3. CSS Maintenance Due lists equipment whose service is overdue by date or by running hours.
4. CSS Run Performance ranks runs by OEE. A run with no machine rate shows as not calculated, not as zero.
5. You only ever see the units you have been given.
6. Managers and approvers also have a Management Dashboard (Operations > Reports & KPIs): headline numbers against the previous period, trends, units side by side, and a list of what needs attention. Click any record in the list to open it.

Where: `/app/query-report/CSS Downtime Analysis`

### Safety inspections and incidents

Safety inspections follow a checklist. Failed items are flagged for the safety officer, and accidents or near misses are reported as incidents.

1. Open CSS Safety Inspection and create a new one.
2. Answer every checklist question honestly. Failing an item is not a punishment, it makes sure someone follows up.
3. Save. The safety officer sees failures.
4. Use CSS Safety Incident for an accident or near miss.

Where: `/app/css-safety-inspection`

### Attendance

Attendance comes from the fingerprint feed, from supervisors on the phone page, or both compared, depending on the administrator's setting.

1. Open CSS Attendance Record to see who worked and for how long.
2. When both sources are on, a mismatch beyond the allowed minutes is flagged so a person can check it.
3. Supervisors add missing attendance from the Phone Entry page.

Where: `/app/css-attendance-record`

### Using Help, the tour and the assistant

The Help button opens an assistant that understands plain words and typing mistakes, answers live questions, shows you where things are, and runs jobs for administrators after a confirm. It works on phones and offline.

1. Press Help at the bottom right of any page. On a phone it opens full screen.
2. Type in your own words. Spelling mistakes do not matter: the assistant works out what you meant, and if it is not sure it offers choices to tap.
3. Ask for live facts: how is our OEE this month, what is the downtime this week, which approvals are waiting for me, show the latest flagged runs, what are the dashboard targets. Answers come from the same numbers as the Management Dashboard, and only what you are allowed to see.
4. Ask where something is: where do I find the approval policy. You get buttons that open the right page.
5. Administrators can also ask for jobs: set up everything with proposed defaults, switch on the approval rules, set the OEE target to 80, test the RMS link, pull attendance now, set up company basics. Each job shows a card first. Nothing happens until you press Confirm.
6. If something fails, the assistant says what happened in plain words and offers Try again. It is never your fault.
7. There is a microphone button where your browser supports speaking. Your chat is kept on this device until you press Clear chat.
8. With no signal the assistant answers from the guide saved on this device. Phone entries also work offline at /css-entry. Anything that needs live figures or a job needs a connection.
9. Choose Take the tour to see the guided walk-through again, or Read the guide for the full written guide.

Where: `/app/css-guide`

### Starter data: load, edit and remove

Starter data fills the system with labelled placeholders so it works before the real figures are known. You can replace or remove any of it.

1. Quickest start: press Set up everything with proposed defaults. It loads the starter data, the proposed dashboard figures and approval policy, and a practice run in one go. Nothing is switched on that changes how people work.
2. Open CSS Starter Setup.
3. Press Load starter data. Units, warehouses, items, recipes, machines, a loss tolerance, quality limits, shifts and a safety checklist are added. Loading again only adds what is missing.
4. Press Build a practice run to create one run through the whole chain, so you can try the phone page and the reports.
5. Replace the placeholders with real figures as you get them. Edit a normal record directly; for a locked one, Cancel then Amend.
6. When you no longer need a placeholder, press Remove unused starter data. Anything already used is kept and listed with the reason.

Where: `/app/css-starter-setup`

### Company structure and who owns which warehouse

Units form the company tree. Each warehouse, machine and record belongs to a unit, and people only see the units they are given.

1. Open CSS Organizational Unit. The tree runs group, company, factory, then production unit.
2. Rename a unit from its form. A structural change asks for a reason and is kept in the history.
3. To give a warehouse an owner, open the Warehouse and set CSS Organizational Unit.
4. To let another unit see a warehouse's stock, add that unit under Shared with CSS Organizational Units.
5. Use Is Active to switch a unit off instead of deleting it.

Where: `/app/css-organizational-unit`

### Adding people and giving them access

A person needs a user account, one or more roles for what they may do, and a unit for where they may do it.

1. Open User and press Add User. Enter their email and name, then Save.
2. Under Roles, tick the CSS roles for the job: for example Production Executor for a supervisor, Production Approver for a manager, Quality Inspector for QA.
3. Open CSS Organizational Unit Access and add a row for the person and each unit they work in.
4. They sign in with the link emailed to them. If it did not arrive, open the user and use Reset Password.
5. To remove someone, untick Enabled on their user. Their history stays.

Where: `/app/user`

### Naming approvers

Limits, rates and substitutions need a named approver who is a different person from whoever prepared the record.

1. Create each approver as a User and give them the matching CSS approver role.
2. On the record, set Approved By to that person. Only they can submit it.
3. The preparer cannot approve their own record. Administrator is the exception, as a break-glass account.
4. Once real approvers exist, remove the CSS roles from the Administrator account.
5. Then create an Approval Workflow Rule so the system asks for those approvals. See Setting up approval rules.

Where: `/app/css-loss-tolerance`

### Machine rates and capacity

A capacity profile says how fast a machine runs, how available it is and how many operators it needs. Plans and OEE use it.

1. Open CSS Machine Capacity Profile.
2. Each profile belongs to one machine and one product for a period.
3. Enter the validated rate per hour, the availability percentage and the operators needed.
4. To change a submitted profile, Cancel it and Amend. The old version stays in the history.
5. A run on a machine with no rate shows OEE as not calculated.

Where: `/app/css-machine-capacity-profile`

### Loss tolerance

Loss tolerance is the percentage of material the factory accepts losing. Losses above it are flagged. Only administrators set it.

1. Open CSS Loss Tolerance.
2. A company-wide figure applies everywhere.
3. Add a narrower one for a unit, an item, or both. The most specific one wins.
4. Set the dates it applies, the approver, and a source note.
5. To change it later, Cancel and Amend.

Where: `/app/css-loss-tolerance`

### Quality limits

A quality specification lists the inspections a product must pass, using inspection templates that hold the individual limits.

1. Open Quality Inspection Template to define the checks and their limits.
2. Open CSS Quality Specification, choose the product and unit, and add the stages: in process and finished product.
3. Add the approver and the source note, then submit.
4. To change limits later, edit the template or Cancel and Amend the specification.

Where: `/app/css-quality-specification`

### Shift patterns

A shift pattern defines the start and end times for a unit and how many operators are normally available.

1. Open CSS Production Shift Pattern.
2. Create or edit a shift for each production unit: name, start, end and default operators.
3. Tick the days it works.
4. Plans use these shifts to build the schedule.

Where: `/app/css-production-shift-pattern`

### Downtime reasons list

The drop-down of reasons for machine stops is yours to manage. Every reason needs a category.

1. Open CSS Downtime Reason.
2. Add a new reason with a clear name and pick its category.
3. To retire one, untick Is Enabled. It disappears from the drop-down and keeps its history.
4. Do not delete a reason that has been used.

Where: `/app/css-downtime-reason`

### Choosing the attendance source

Choose whether production reports use the RMS fingerprint feed, this app's own records, or both compared.

1. Open CSS Attendance Settings.
2. Pick CSS-RMS Fingerprint, Production App Records or Both (Compare).
3. Set the mismatch tolerance in minutes for the comparison.
4. You can change this at any time.

Where: `/app/css-attendance-settings`

### Reviewing phone entries

Entries from the phone page land in an inbox. A reviewer applies them to the run or attendance, or rejects them with a reason.

1. Open CSS Offline Entry and filter on Pending Review.
2. Open an entry, check the details, and apply it. It is added to the run or attendance record.
3. Reject with a short reason if it is wrong. The person sees the reason on their phone.
4. Entries outside the shift's time window are refused by the system.

Where: `/app/css-offline-entry`

### Backups and reset

Back up every night to a different place. Reset starter data from the Starter Setup page; reset a whole test site only with a backup in hand.

1. Run the backup script on the server every night and copy the files to a different provider.
2. Test a restore on a spare site at least once.
3. To undo placeholders only, use Remove unused starter data.
4. To wipe a whole site, take a backup first. This deletes real data, so use it on test sites only.

Where: `/app/css-starter-setup`

### Setting up the assistant

The assistant works out of the box from the built-in guide. Add an API key to switch on the AI mode, which understands free-form questions.

1. Open CSS Assistant Settings.
2. Tick Use AI and paste the API key. The key is stored encrypted and never shown again.
3. Choose how many questions each person can ask per hour.
4. Tick Allow actions if you want the assistant to be able to propose jobs such as loading starter data or adding a downtime reason. It always asks for a click to confirm first.
5. With AI on, each question and the small amount of context around it is sent to the AI provider. Business figures are only included when the person asks for them.

Where: `/app/css-assistant-settings`

### Going live: replace placeholders in order

Replace the starter placeholders with real figures in a sensible order. The system keeps working all the way through.

1. Units and warehouse ownership.
2. Real users, roles, unit access and approvers.
3. Real products and recipes.
4. Machine rates and shift patterns, then loss tolerance.
5. Quality limits and the safety checklist wording.
6. Remove the starter data nothing uses any more.

Where: `/app/css-starter-setup`

### Asking for approval and deciding a request

Some records, such as a production plan or a loss tolerance, need a named approver before they are final. You ask from the record, and the approver is told through a To Do.

1. Prepare the record and save it as a draft.
2. If an approval rule applies, a Request Approval button appears on the form. Press it and choose the approver (and an escalation approver if asked).
3. The approver gets a To Do and opens the Approval Request. They press Approve or Reject and must give a short reason.
4. The approver must be someone other than you and the record's owner. The system will not let you choose yourself.
5. If the approver does not act in time, the request is escalated to the next person. Its status shows where it is.
6. No Request Approval button? Then no rule applies to this record yet. Ask your administrator.

Where: `/app/css-approval-request`

### Setting up approval rules

A rule says which role must approve a type of record, for which company or unit, between which dates. No rules exist until you create them.

1. The quickest way is Approval Policy, which holds proposed defaults. Use this page only for a single rule outside that table.
2. Open Approval Workflow Rules and create a new one.
3. Choose the document type, for example Production Plan or Loss Tolerance, and the role that must approve it.
4. Leave Company and Unit blank to cover everyone, or fill them in to narrow it. The most specific rule wins. Two equally specific rules at the same time are refused.
5. Set Valid From and Valid To. Optionally set an Escalation Role and the hours to wait before escalating.
6. Submit the rule. To change it later, cancel and amend it.
7. Make sure real people hold the approver role. They also need ordinary ERPNext access to the company (for example a Stock or Accounts role), or they will not appear in the approver list.

Where: `/app/css-approval-workflow-rule`

### Covering for an absent approver

A delegation lets a named person approve in place of another for a set period. It is recorded with a reason and who authorised it.

1. Open Approval Delegations and create a new one.
2. Choose the approver who is away, the replacement, the role and, if needed, the company and unit.
3. Set the dates and write the reason. Add who authorised it.
4. Submit it. While it is valid, the replacement can decide requests for that role and scope.
5. When the approver is back, let it expire or cancel it.

Where: `/app/css-approval-delegation`

### Frozen plans and older plans

When a Production Plan is approved, the settings it used are frozen in a verified snapshot, and each run links to it. A later change to a rate or limit cannot silently change old records.

1. Approve a plan as usual. The snapshot is created automatically and checked with a fingerprint.
2. Each manufacturing run records which approved snapshot it follows.
3. Plans approved before this feature are not reconstructed. Cancel and amend them before using them for new runs.
4. To change a plan, cancel and amend it. The old snapshot stays as history.

Where: `/app/css-production-plan`

### Seeing the organization as it was on a past date

Every change to a unit's name, type, parent, company or active status is recorded with who, when and why, and the tree can be shown as it stood on any past day.

1. Open Organization As Of (CSS Administration, Organization & Access).
2. Choose the date and, if you like, one company. The units are listed as they stood at the end of that day.
3. Each line shows who made the last change before that date and the reason they gave.
4. Record intact says No if a line was altered outside the system. That should never happen; report it.
5. Units that existed before this feature was added start from one Baseline line. Earlier changes to them are not known.
6. Organization History lists every line. Lines cannot be edited or deleted.

Where: `/app/query-report/CSS%20Organization%20As%20Of`

### Seeing the rates and limits that applied on a past date

Every time a machine rate, loss tolerance, quality specification, calendar or recipe is approved or withdrawn, or a shift, item, machine, warehouse, downtime reason, KPI or unit of measure really changes, the system records it. You can then show what was in force on any past day.

1. Machine rates, loss tolerances and quality specifications are changed by cancelling the old record and amending it. Each approval and each withdrawal is now written down automatically, with who and when.
2. Open Rates and Limits As Of in CSS Administration. Choose a date, and if you like a company or a kind.
3. The table shows what was recorded as in force on that date: the figures, the dates it is valid for, who recorded it and when.
4. Records that were already in force before history began show from the day history began; earlier changes to them are not known.
5. Each line carries a fingerprint. Record intact says Yes while the line is unchanged; NO means someone altered it in the database.
6. The lines cannot be added, edited or deleted by hand. Rates and Limits History lists them all.
7. The Kind filter narrows the list to one kind of record, for example Item or Shift. Saving a record without changing a recorded figure adds nothing.

Where: `/app/query-report/CSS%20Rules%20As%20Of`

### Is accounting and inventory ready? The readiness checklist

One page that says what is done, what is only a proposed start, and who must supply the rest: the accountant or CSS.

1. On Starter Setup press Set up company basics. It creates the company CSS Group in naira with ERPNext's standard chart of accounts and this year's fiscal year, if they do not exist. Nothing is changed if they do.
2. Open Accounts and Inventory Readiness in CSS Administration.
3. Done means it exists. Proposed means a starting point that someone must review, such as the chart of accounts. Needs accountant and Needs CSS mean the system cannot and will not invent it.
4. Tax: ERPNext makes a Nigeria tax template automatically at 5%. Nigeria's VAT has been 7.5% since 2020, so the accountant must check every rate and add withholding tax.
5. Inventory: real items, warehouses and the opening stock count come from CSS. Stock valuation (FIFO or moving average) is confirmed by the accountant before real stock is valued.
6. Payroll is not calculated here. HRMS is not installed; attendance is only measured through the RMS link.
7. The checklist reads live data, so it changes as the accountant and storekeepers finish their parts.

Where: `/app/query-report/CSS%20Readiness%20Checklist`

### Printing a plan, a run or a reconciliation

Each plan, manufacturing run and reconciliation has a ready printed form with a place to sign.

1. Open the record, then press the Print button (or the menu, then Print).
2. Choose the CSS format: Production Plan Sheet, Manufacturing Run Sheet or Reconciliation Report.
3. Press Print or Get PDF. Drafts are stamped DRAFT - NOT FINAL so nobody mistakes them for approved paper.
4. The sign-off boxes at the bottom are for name, signature and date.
5. The plan sheet shows the annual, monthly and weekly targets. The daily and shift targets stay in the system.

Where: `/app/css-manufacturing-run`

### Approval policy: proposed defaults you can edit

The system arrives with a proposed approval policy so you can react to something concrete. Change it to suit CSS, then switch it on.

1. Open Approval Policy (CSS Administration, Approvals & People). The table already lists who approves each kind of record and who it escalates to.
2. Edit any row, add a row, or untick Include for things you do not want controlled yet. Each row needs both an escalation role and hours, or neither.
3. Choose the company and how many months the rules stay valid.
4. Press Switch on approval rules. The system creates the real rules. Anything already in force is left alone.
5. If you are not the Administrator, a different manager must activate the rules you created. They are listed as waiting.
6. The Status table shows what is in force and whether it matches this table. Change a rule later by editing the table and cancelling the old rule first.

Where: `/app/css-policy-settings`

### Changing what the dashboard numbers mean

Each number on the Management Dashboard has a plain-words definition, a target and a direction. All of it is yours to edit.

1. Open KPI Definitions (CSS Administration, Approvals & People).
2. Open a figure. Change its name, its definition in plain words, the unit, and whether lower is better.
3. Set a target. The dashboard tile turns green when the target is met and red when it is missed. Leave it empty for no target.
4. Untick Show on the dashboard to hide a figure.
5. You cannot add a brand new figure here: the dashboard can only calculate the ones listed. Ask for a new one to be built.
6. Your edits are never overwritten when the system is updated.

Where: `/app/css-kpi-definition`

### Placing the CSS-RMS attendance link

Place the CSS-RMS address and a revocable read-only token in one place. The app then reads attendance from RMS every hour.

1. In CSS-RMS (as Super Admin), create an integration token: read-only, attendance only, with an expiry date. Copy it once. The design for this RMS feature is in docs/RMS_INTEGRATION_TOKEN.md.
2. Open Attendance Settings (CSS Administration). In CSS-RMS link, tick Use the CSS-RMS link, type https://cssgrouprms.com and paste the token. The token is stored encrypted and is not shown again.
3. Save, then press Test connection. It says whether the token works and how many rows came back for today. It never shows the content.
4. Press Pull attendance now to load the last few days. After that the app reads again every hour while the link is on.
5. Choose the attendance source at the top: RMS fingerprint, the production app's own records, or both compared. If you choose the app's own records, the hourly read stops.
6. Hand-marked absence, leave and holiday days and days with no hours are skipped, never guessed.
7. When the work is finished, switch the token off in RMS and untick the link here. Nothing else is left open.

Where: `/app/css-attendance-settings`

### Which stock needs ordering, and how fast stock turns over

The system works out for each stock item how many days are left and whether it is time to order, using real daily use.

1. Open Stock Reorder in Reports. Each item shows what is in stock, the average used per day over the last 30 days, and the days left.
2. Reorder point = daily use x lead time + safety stock. Status: Reorder now, Getting low, OK, No recent use, or Set lead time.
3. Set lead time and safety stock on each item; until then the row says Set lead time instead of guessing.
4. The Management Dashboard shows the count as Items to reorder; click it to open this report.
5. Stock Turnover shows how many times a year stock is used up and how many days it sits. It uses stock now as the average, so treat it as an estimate until a year of history exists.

Where: `/app/query-report/CSS%20Stock%20Reorder`

### Overtime, crew size and cost per unit

Three reports answer: who worked beyond the normal day, is each machine over or under staffed, and what does a unit cost in energy.

1. Overtime: time present beyond the standard day (8 hours, change it in Attendance Settings) from the attendance source you chose.
2. Staffing and Output: average crew per machine against the operators needed per shift on its capacity profile: More people than needed, Fewer people than needed or About right.
3. Cost per Unit: materials consumed + labour (person-hours x the rate set in Attendance Settings) + energy + repairs, divided by good output. A missing part is named and the row says Complete: No. Nothing is guessed.

Where: `/app/query-report/CSS%20Overtime`

### What the report status means

Every run shows one status in plain words so everyone reads the same thing.

1. Draft: still being filled in. Submitted: handed in, waiting for its reconciliation.
2. Under review: the reconciliation is drafted. Flagged: the system found something to explain (odd figures or a loss over tolerance).
3. Approved: the reconciliation is submitted. Returned: the run or its reconciliation was cancelled and must be redone.
4. The dashboard shows how many runs are in each status.

Where: `/app/css-manufacturing-run`

### The pre-shift ready check

Before work starts, the supervisor confirms the machine, materials, workers and safety are ready.

1. Open Shift Readiness Check and pick the machine, day and shift.
2. Tick the four statements only when each is true. The form will not submit until all four are ticked; write anything not ready in the notes.
3. An administrator can make this compulsory in Policy Settings: then a run cannot be submitted without it. It is off until you switch it on.

Where: `/app/css-shift-readiness-check`

### The independent auditor

A person with the CSS Auditor role can open any record and report in every unit and its history, and can change nothing.

1. Give the role to the auditor in User. They need no other CSS role.
2. They can open every unit's runs, reports, histories and the dashboard, but cannot create, edit, submit, cancel or delete anything.

Where: `/app/user`

### Is the system ready for go-live? (Release Readiness Checklist)

One list of everything that must be true before the factory relies on the system, with an owner, evidence and a pass rule for each.

1. Open Release Readiness Checklist in CSS Administration and press Refresh automatic checks.
2. Lines marked Checked by the system pass or fail by themselves (for example: approval policy switched on, real bank account, labour rate set).
3. Every other line needs a person: type who owns it, what was seen, and only then set Passed. The form refuses Passed without an owner and evidence.
4. The summary at the top counts how many lines have passed. Go live only when every line you care about has passed.

Where: `/app/css-release-readiness`

### Who changed a setting, and when

A list of changes to shifts, calendars, downtime reasons, items, machines, recipes, warehouses, units and settings, with who and when.

1. Open Configuration Changes in CSS Administration. Pick the dates, and optionally the kind of record.
2. Each line shows who changed which record and the old and new value.
3. Machine rates, loss tolerances, quality specifications and the organisation chart have their own tamper-proof history (Rates and Limits As Of).

Where: `/app/query-report/CSS%20Configuration%20Changes`
