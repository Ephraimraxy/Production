import frappe
from frappe import _
from frappe.utils import getdate

from css_group_core import reports_kpi
from css_group_core.management import get_permitted_maintenance_events, get_permitted_unit_names


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.get("company"):
		frappe.throw(_("Company is required."))
	within_days = int(filters.get("due_within_days") or 30)
	if within_days < 0:
		frappe.throw(_("Due within (days) cannot be negative."))
	unit_names = get_permitted_unit_names(filters.company, filters.get("css_organizational_unit"))
	events = get_permitted_maintenance_events(filters.company, unit_names)
	rows = reports_kpi.maintenance_due_rows(events, events, getdate(), within_days)
	return get_columns(), rows


def get_columns():
	return [
		{"label": _("Asset"), "fieldname": "asset", "fieldtype": "Link", "options": "Asset", "width": 150},
		{"label": _("Maintenance Event"), "fieldname": "maintenance_event", "fieldtype": "Link", "options": "CSS Maintenance Event", "width": 170},
		{"label": _("Unit"), "fieldname": "css_organizational_unit", "fieldtype": "Link", "options": "CSS Organizational Unit", "width": 150},
		{"label": _("Event Type"), "fieldname": "event_type", "fieldtype": "Data", "width": 110},
		{"label": _("Why Due"), "fieldname": "due_reason", "fieldtype": "Data", "width": 190},
		{"label": _("Hours Status"), "fieldname": "hours_status", "fieldtype": "Data", "width": 110},
		{"label": _("Hours Remaining"), "fieldname": "hours_remaining", "fieldtype": "Float", "width": 130},
		{"label": _("Next Service Date"), "fieldname": "next_service_date", "fieldtype": "Date", "width": 130},
		{"label": _("Days To Due"), "fieldname": "days_to_due", "fieldtype": "Int", "width": 100},
		{"label": _("Avg Minutes To Start"), "fieldname": "avg_minutes_to_start", "fieldtype": "Float", "width": 150},
		{"label": _("Total Repair Minutes"), "fieldname": "total_repair_minutes", "fieldtype": "Float", "width": 150},
	]
