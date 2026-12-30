# CSS Production Suite: User guide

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

1. **Your home page**. Operations is your home page. Every tool you can use is listed in groups on the right, and in the menu on the left. If you cannot see something, you have not been given access to it yet.
2. **The numbers at a glance**. The cards at the bottom of the home page show what needs attention: maintenance that is overdue, runs with warnings, and hours lost to downtime in the last 30 days.
3. **Production runs**. A run is one shift on one machine. Open Manufacturing Run to see what was planned, what was made, the downtime and the efficiency score.
4. **Entering data from the floor**. On a phone, open the Phone Entry page (your address followed by /css-entry). It works with no signal: entries wait on the phone and are sent when the network returns.
5. **Attendance**. Attendance Record shows who worked and for how long. Supervisors add anything that is missing from the phone page.
6. **Reconciliation**. Production Reconciliation checks that what went in equals what came out plus what is explained as waste. Anything above the allowed loss is flagged.
7. **Quality checks**. Quality Inspection records the checks on a product against its limits. Quality Action tracks what is done about a failure.
8. **Equipment and maintenance**. Maintenance Event shows service work and what is due. Report a breakdown here so it is planned and not forgotten.
9. **Safety**. Safety Inspection follows a checklist and flags failed items for the safety officer. Report any accident or near miss straight away.
10. **Reports**. Reports turn the entries into answers: where time is lost, what maintenance is due, and how each run performed. Open Reports in the left menu. Managers also get a Management Dashboard with trends and a needs-attention list.
11. **Help is always here**. Press Help at the bottom of any page to ask the assistant a question, read the written guide or take this tour again.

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

### Asking for approval and deciding a request

Some records, such as a production plan or a loss tolerance, need a named approver before they are final. You ask from the record, and the approver is told through a To Do.

1. Prepare the record and save it as a draft.
2. If an approval rule applies, a Request Approval button appears on the form. Press it and choose the approver (and an escalation approver if asked).
3. The approver gets a To Do and opens the Approval Request. They press Approve or Reject and must give a short reason.
4. The approver must be someone other than you and the record's owner. The system will not let you choose yourself.
5. If the approver does not act in time, the request is escalated to the next person. Its status shows where it is.
6. No Request Approval button? Then no rule applies to this record yet. Ask your administrator.

Where: `/app/css-approval-request`

### Printing a plan, a run or a reconciliation

Each plan, manufacturing run and reconciliation has a ready printed form with a place to sign.

1. Open the record, then press the Print button (or the menu, then Print).
2. Choose the CSS format: Production Plan Sheet, Manufacturing Run Sheet or Reconciliation Report.
3. Press Print or Get PDF. Drafts are stamped DRAFT - NOT FINAL so nobody mistakes them for approved paper.
4. The sign-off boxes at the bottom are for name, signature and date.
5. The plan sheet shows the annual, monthly and weekly targets. The daily and shift targets stay in the system.

Where: `/app/css-manufacturing-run`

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
