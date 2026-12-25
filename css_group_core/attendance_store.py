"""Store and read attendance rows from the two sources."""
import datetime
import json
import math

import frappe

from css_group_core.attendance_source import APP, RMS, get_selected_source, resolve_attendance


@frappe.whitelist()
def import_rms_attendance(rows):
	"""Receive fingerprint-clock rows pushed from CSS-RMS (read-only feed; RMS is never written to)."""
	frappe.only_for(("CSS Attendance Feed", "CSS Core Manager", "System Manager"))
	if isinstance(rows, str):
		try:
			rows = json.loads(rows)
		except (ValueError, RecursionError):
			frappe.throw("The rows could not be read. Send a list of rows.")
	if not isinstance(rows, list) or len(rows) > 2000:
		frappe.throw("Send a list of at most 2000 rows.")
	saved = updated = 0
	errors = []
	for row in rows:
		try:
			employee, day, minutes = _clean_row(row)
		except (KeyError, TypeError, ValueError) as exc:
			errors.append({"row": _shown(row), "message": _plain(exc)})
			continue
		name = frappe.db.exists("CSS Attendance Record", {"employee_ref": employee, "attendance_date": day, "source": RMS})
		if name:
			frappe.db.set_value("CSS Attendance Record", name, "minutes_present", minutes)
			updated += 1
		else:
			frappe.get_doc({"doctype": "CSS Attendance Record", "employee_ref": employee,
				"attendance_date": day, "minutes_present": minutes, "source": RMS}).insert()
			saved += 1
	return {"saved": saved, "updated": updated, "errors": errors}


def _shown(row):
	"""The row as it is echoed back in an error: short, so a huge row cannot be bounced back."""
	text = json.dumps(row, default=str)
	return row if len(text) < 600 else text[:200] + "..."


def _plain(error):
	if isinstance(error, KeyError):
		return f"Row has no {error.args[0]}."
	return str(error)[:200]


def _clean_row(row):
	if not isinstance(row, dict):
		raise ValueError("Each row must be an object with employee, date and minutes_present.")
	employee = row["employee"]
	if isinstance(employee, bool) or not isinstance(employee, (str, int)):
		raise ValueError("Employee missing or not valid.")
	employee = str(employee).strip()
	if not employee or len(employee) > 140:
		raise ValueError("Employee missing or too long.")
	if not isinstance(row["date"], (str, datetime.date)):
		raise ValueError("Date is missing or not valid.")
	try:
		day = frappe.utils.getdate(row["date"])
	except Exception:
		raise ValueError("Date is not a valid date.") from None
	minutes = row["minutes_present"]
	if isinstance(minutes, bool) or not isinstance(minutes, (int, float, str)):
		raise ValueError("Minutes present is not a number.")
	try:
		minutes = float(minutes)
	except ValueError:
		raise ValueError("Minutes present is not a number.") from None
	if not math.isfinite(minutes) or minutes < 0 or minutes > 1440:
		raise ValueError("Minutes must be a number between 0 and 1440.")
	return employee, day, minutes


def _rows(source, date_from, date_to):
	return [
		{"employee": r.employee_ref, "date": str(r.attendance_date), "minutes_present": r.minutes_present}
		for r in frappe.get_all("CSS Attendance Record",
			filters={"source": source, "attendance_date": ["between", [date_from, date_to]]},
			fields=["employee_ref", "attendance_date", "minutes_present"])
	]


@frappe.whitelist()
def get_attendance(date_from, date_to):
	"""Attendance for reports, using the source the admin selected."""
	frappe.only_for(("CSS Core User", "CSS Core Manager", "System Manager"))
	for value in (date_from, date_to):
		try:
			frappe.utils.getdate(value)
		except Exception:
			frappe.throw("Give the dates as YYYY-MM-DD.")
	tolerance = frappe.db.get_single_value("CSS Attendance Settings", "mismatch_tolerance_minutes") or 15
	result = resolve_attendance(get_selected_source(), _rows(RMS, date_from, date_to), _rows(APP, date_from, date_to), tolerance)
	result["source"] = get_selected_source()
	return result
