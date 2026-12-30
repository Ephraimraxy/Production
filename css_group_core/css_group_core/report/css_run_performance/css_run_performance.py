import frappe
from frappe import _

from css_group_core import report_status, reports_kpi
from css_group_core.management import get_permitted_runs, get_permitted_unit_names, validate_report_dates

RUN_FIELDS = [
	"name",
	"shift_date",
	"css_organizational_unit",
	"workstation",
	"availability_percent",
	"performance_percent",
	"quality_percent",
	"oee_percent",
	"ideal_rate_per_hour",
	"units_per_operator",
	"total_downtime_minutes",
	"integrity_flag_count",
	"integrity_flags",
]


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_report_dates(filters)
	unit_names = get_permitted_unit_names(filters.company, filters.get("css_organizational_unit"))
	runs = get_permitted_runs(filters.company, unit_names, filters.from_date, filters.to_date, RUN_FIELDS)
	rows = reports_kpi.run_performance_rows(runs, flagged_only=bool(int(filters.get("flagged_only") or 0)))
	statuses = report_status.statuses_for([{"name": r.name, "docstatus": 1, "integrity_flag_count": r.get("integrity_flag_count")} for r in runs])
	for row in rows:
		row["status"] = statuses.get(row["manufacturing_run"], "Submitted")
	return get_columns(), rows


def get_columns():
	return [
		{"label": _("Manufacturing Run"), "fieldname": "manufacturing_run", "fieldtype": "Link", "options": "CSS Manufacturing Run", "width": 170},
		{"label": _("Report status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{"label": _("Shift Date"), "fieldname": "shift_date", "fieldtype": "Date", "width": 100},
		{"label": _("Unit"), "fieldname": "css_organizational_unit", "fieldtype": "Link", "options": "CSS Organizational Unit", "width": 150},
		{"label": _("Workstation"), "fieldname": "workstation", "fieldtype": "Link", "options": "Workstation", "width": 130},
		{"label": _("OEE (%)"), "fieldname": "oee_percent", "fieldtype": "Percent", "width": 90},
		{"label": _("Availability (%)"), "fieldname": "availability_percent", "fieldtype": "Percent", "width": 120},
		{"label": _("Performance (%)"), "fieldname": "performance_percent", "fieldtype": "Percent", "width": 120},
		{"label": _("Quality (%)"), "fieldname": "quality_percent", "fieldtype": "Percent", "width": 100},
		{"label": _("Units per Operator"), "fieldname": "units_per_operator", "fieldtype": "Float", "width": 130},
		{"label": _("Downtime (hours)"), "fieldname": "downtime_hours", "fieldtype": "Float", "width": 120},
		{"label": _("Integrity Flags"), "fieldname": "integrity_flag_count", "fieldtype": "Int", "width": 110},
		{"label": _("Flag Details"), "fieldname": "integrity_flags", "fieldtype": "Data", "width": 300},
	]
