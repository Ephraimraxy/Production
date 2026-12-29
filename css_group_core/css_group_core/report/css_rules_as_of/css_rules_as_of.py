import frappe
from frappe import _

from css_group_core import rule_history


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rule_history.require_manager()
	if not filters.get("as_of"):
		frappe.throw(_("Choose the date to look at."))
	rows = rule_history.rules_as_of(filters.as_of, filters.get("company"), filters.get("kind"))
	for r in rows:
		r["intact"] = _("Yes") if rule_history.verify_line(r) else _("NO - altered")
	first = frappe.get_all("CSS Rule History", filters={"event": "Baseline"}, pluck="changed_on", order_by="changed_on asc", limit=1)
	message = _("Shows the rates, tolerances and specifications that were recorded as in force on that date. ")
	if first:
		message += _("Records that existed before history began are shown from {0}; earlier changes to them are not known.").format(
			frappe.utils.format_datetime(first[0]))
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Kind"), "fieldname": "rule_type", "fieldtype": "Data", "width": 140},
		{"label": _("Record"), "fieldname": "source_name", "fieldtype": "Data", "width": 150},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Data", "width": 130},
		{"label": _("Machine"), "fieldname": "workstation", "fieldtype": "Data", "width": 130},
		{"label": _("Unit"), "fieldname": "organizational_unit", "fieldtype": "Data", "width": 130},
		{"label": _("Figures"), "fieldname": "figures", "fieldtype": "Data", "width": 320},
		{"label": _("Valid from"), "fieldname": "valid_from", "fieldtype": "Date", "width": 100},
		{"label": _("Valid to"), "fieldname": "valid_to", "fieldtype": "Date", "width": 100},
		{"label": _("Recorded on"), "fieldname": "changed_on", "fieldtype": "Datetime", "width": 150},
		{"label": _("Recorded by"), "fieldname": "changed_by", "fieldtype": "Data", "width": 160},
		{"label": _("Record intact"), "fieldname": "intact", "fieldtype": "Data", "width": 110},
	]
