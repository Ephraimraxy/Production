import frappe
from frappe import _

from css_group_core import workforce


def execute(filters=None):
	filters = frappe._dict(filters or {})
	frappe.only_for(("CSS Core User", "CSS Core Manager", "System Manager", "CSS Auditor"))
	end = frappe.utils.getdate(filters.get("to_date") or frappe.utils.nowdate())
	start = frappe.utils.getdate(filters.get("from_date") or frappe.utils.add_days(end, -29))
	if (end - start).days + 1 > workforce.MAX_DAYS:
		frappe.throw(_("Choose a period of {0} days or less.").format(workforce.MAX_DAYS))
	rows, source = workforce.overtime_rows(str(start), str(end))
	message = _("Overtime is time present beyond {0} hours in a day. Attendance source: {1}. Change the standard day in Attendance Settings.").format(
		f"{workforce.standard_minutes() / 60:g}", source)
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Employee"), "fieldname": "employee", "fieldtype": "Data", "width": 160},
		{"label": _("Days present"), "fieldname": "days", "fieldtype": "Int", "width": 100},
		{"label": _("Hours worked"), "fieldname": "hours_worked", "fieldtype": "Float", "width": 110},
		{"label": _("Overtime hours"), "fieldname": "overtime_hours", "fieldtype": "Float", "width": 120},
		{"label": _("Days with overtime"), "fieldname": "overtime_days", "fieldtype": "Int", "width": 130},
		{"label": _("Longest day (hours)"), "fieldname": "longest_day_hours", "fieldtype": "Float", "width": 140},
	]
