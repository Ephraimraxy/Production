import frappe
from frappe import _

from css_group_core import org_history


def execute(filters=None):
	filters = frappe._dict(filters or {})
	org_history.require_manager()
	if not filters.get("as_of"):
		frappe.throw(_("Choose the date to look at."))
	rows = org_history.structure_as_of(filters.as_of, filters.get("company"))
	for r in rows:
		r["intact"] = _("Yes") if org_history.verify_line(r) else _("NO - altered")
		r["active"] = _("Active") if r["is_active"] else _("Inactive")
	baseline = frappe.get_all("CSS Organizational Unit History", filters={"event": "Baseline"}, pluck="changed_on", order_by="changed_on asc", limit=1)
	first = baseline[0] if baseline else None
	message = _("Units appear from the date their first history line was recorded. ")
	if first:
		message += _("Units that existed before history began are shown from {0}; earlier changes to them are not known.").format(
			frappe.utils.format_datetime(first))
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Link", "options": "CSS Organizational Unit", "width": 150},
		{"label": _("Name"), "fieldname": "unit_name", "fieldtype": "Data", "width": 170},
		{"label": _("Type"), "fieldname": "unit_type", "fieldtype": "Data", "width": 120},
		{"label": _("Parent"), "fieldname": "parent_unit", "fieldtype": "Data", "width": 140},
		{"label": _("Company"), "fieldname": "company", "fieldtype": "Data", "width": 120},
		{"label": _("Status"), "fieldname": "active", "fieldtype": "Data", "width": 80},
		{"label": _("Last change"), "fieldname": "changed_on", "fieldtype": "Datetime", "width": 150},
		{"label": _("Changed by"), "fieldname": "changed_by", "fieldtype": "Data", "width": 160},
		{"label": _("Reason"), "fieldname": "change_reason", "fieldtype": "Data", "width": 260},
		{"label": _("Record intact"), "fieldname": "intact", "fieldtype": "Data", "width": 110},
	]
