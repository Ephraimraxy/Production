import frappe
from frappe import _

from css_group_core import accounts_setup


def execute(filters=None):
	filters = frappe._dict(filters or {})
	accounts_setup.require_manager()
	rows = accounts_setup.readiness(filters.get("company") or accounts_setup.COMPANY)
	open_items = sum(1 for r in rows if r["status"] in (_("Needs CSS"), _("Needs accountant")))
	message = _("{0} of {1} items still need someone. Proposed means a starting point that must be reviewed.").format(open_items, len(rows))
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Area"), "fieldname": "area", "fieldtype": "Data", "width": 130},
		{"label": _("Check"), "fieldname": "check", "fieldtype": "Data", "width": 260},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 130},
		{"label": _("What we see"), "fieldname": "seen", "fieldtype": "Data", "width": 420},
		{"label": _("Who supplies it"), "fieldname": "who", "fieldtype": "Data", "width": 150},
	]
