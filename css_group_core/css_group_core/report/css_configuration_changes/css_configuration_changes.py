import frappe
from frappe import _

from css_group_core import config_changes


def execute(filters=None):
	filters = frappe._dict(filters or {})
	end = filters.get("to_date") or frappe.utils.nowdate()
	start = filters.get("from_date") or frappe.utils.add_days(end, -29)
	data = config_changes.rows(start, end, filters.get("doctype"))
	message = _("Changes to shifts, calendars, downtime reasons, items, machines, recipes, warehouses, units and settings, from the system's change log. "
		"Machine rates, loss tolerances, quality specifications and the organisation chart have their own tamper-proof history.")
	return get_columns(), data, message


def get_columns():
	return [
		{"label": _("When"), "fieldname": "when", "fieldtype": "Datetime", "width": 160},
		{"label": _("Who"), "fieldname": "who", "fieldtype": "Data", "width": 190},
		{"label": _("Kind of record"), "fieldname": "doctype", "fieldtype": "Data", "width": 180},
		{"label": _("Record"), "fieldname": "record", "fieldtype": "Data", "width": 180},
		{"label": _("What changed"), "fieldname": "change", "fieldtype": "Data", "width": 420},
	]
