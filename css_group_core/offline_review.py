import json
from datetime import timedelta

import frappe
from frappe.utils import get_datetime, getdate


def apply_downtime(entry, payload):
	"""Add a downtime row to a DRAFT manufacturing run. Raises ValueError with a plain reason."""
	run_code = (payload.get("run") or "").strip()
	reason = (payload.get("reason") or "").strip()
	try:
		minutes = float(payload.get("minutes"))
	except (TypeError, ValueError):
		minutes = 0
	if not run_code or not reason or minutes <= 0:
		raise ValueError("A downtime entry needs a run code, a reason and minutes before it can be applied.")
	if not frappe.db.exists("CSS Manufacturing Run", run_code):
		raise ValueError(f"Run {run_code} was not found.")
	run = frappe.get_doc("CSS Manufacturing Run", run_code)
	if run.docstatus != 0:
		raise ValueError(f"Run {run_code} is already submitted. Correct it through a new run instead.")
	end = get_datetime(entry.entered_at)
	run.append("downtime_events", {"cause": reason, "from_time": end - timedelta(minutes=minutes), "to_time": end,
		"notes": f"From offline entry {entry.client_id}: {payload.get('details') or ''}"[:500]})
	run.save()
	return f"{run.doctype} {run.name}"


def apply_attendance(entry, payload):
	employee = (payload.get("employee") or "").strip()
	try:
		minutes = float(payload.get("minutes"))
	except (TypeError, ValueError):
		minutes = -1
	if not employee or not 0 <= minutes <= 1440:
		raise ValueError("An attendance entry needs an employee and minutes between 0 and 1440.")
	day = getdate(payload.get("date") or entry.entered_at)
	filters = {"employee_ref": employee, "attendance_date": day, "source": "Production App Records"}
	name = frappe.db.exists("CSS Attendance Record", filters)
	if name:
		frappe.db.set_value("CSS Attendance Record", name, "minutes_present", minutes)
	else:
		name = frappe.get_doc({"doctype": "CSS Attendance Record", **filters, "minutes_present": minutes}).insert().name
	return f"CSS Attendance Record {name}"


APPLIERS = {"Downtime": apply_downtime, "Attendance": apply_attendance}


@frappe.whitelist()
def review_offline_entry(name, action, note=None):
	"""A supervisor marks an inbox entry Applied or Rejected. Downtime and attendance entries are
	written to their records when applied; output and notes are reviewed by hand. Rejection needs a reason."""
	frappe.only_for(("CSS Core Manager", "System Manager"))
	if action not in ("Applied", "Rejected"):
		frappe.throw("Action must be Applied or Rejected.")
	if action == "Rejected" and not (note or "").strip():
		frappe.throw("Give a reason when rejecting an entry.")
	doc = frappe.get_doc("CSS Offline Entry", name)
	if doc.status != "Pending Review":
		frappe.throw(f"This entry is already {doc.status}.")
	if action == "Applied" and doc.entry_type in APPLIERS:
		try:
			doc.applied_reference = APPLIERS[doc.entry_type](doc, json.loads(doc.payload))
		except ValueError as error:
			frappe.throw(str(error))
	doc.status = action
	doc.review_note = note
	doc.save()
	return doc.status
