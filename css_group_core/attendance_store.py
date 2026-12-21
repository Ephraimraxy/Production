"""Store and read attendance rows from the two sources."""
import frappe

from css_group_core.attendance_source import APP, RMS, get_selected_source, resolve_attendance


@frappe.whitelist()
def import_rms_attendance(rows):
	"""Receive fingerprint-clock rows pushed from CSS-RMS (read-only feed; RMS is never written to)."""
	frappe.only_for(("CSS Attendance Feed", "CSS Core Manager", "System Manager"))
	import json

	if isinstance(rows, str):
		rows = json.loads(rows)
	if not isinstance(rows, list) or len(rows) > 2000:
		frappe.throw("Send a list of at most 2000 rows.")
	saved = updated = 0
	errors = []
	for row in rows:
		try:
			employee = str(row["employee"]).strip()
			day = frappe.utils.getdate(row["date"])
			minutes = float(row["minutes_present"])
			if not employee or minutes < 0 or minutes > 1440:
				raise ValueError("Employee missing or minutes out of range.")
		except (KeyError, TypeError, ValueError) as exc:
			errors.append({"row": row, "message": str(exc)})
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
	tolerance = frappe.db.get_single_value("CSS Attendance Settings", "mismatch_tolerance_minutes") or 15
	result = resolve_attendance(get_selected_source(), _rows(RMS, date_from, date_to), _rows(APP, date_from, date_to), tolerance)
	result["source"] = get_selected_source()
	return result
