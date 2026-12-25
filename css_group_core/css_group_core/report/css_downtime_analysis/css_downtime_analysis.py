import frappe
from frappe import _

from css_group_core import reports_kpi
from css_group_core.management import (
	get_downtime_events,
	get_permitted_runs,
	get_permitted_unit_names,
	get_reason_categories,
	validate_report_dates,
)


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_report_dates(filters)
	unit_names = get_permitted_unit_names(filters.company, filters.get("css_organizational_unit"))
	runs = get_permitted_runs(filters.company, unit_names, filters.from_date, filters.to_date, ["name"])
	events = get_downtime_events([run.name for run in runs])
	rows = reports_kpi.downtime_analysis_rows(events, get_reason_categories())
	chart = reports_kpi.downtime_chart(rows)  # built before the Total row so Total is not charted as a category
	if rows:
		rows.append(
			{
				"category": _("Total"),
				"reason": None,
				"events": len(events),
				"hours_lost": reports_kpi.downtime_total_hours(events),
				"share_percent": 100.0 if reports_kpi.downtime_total_hours(events) else 0.0,
				"indent": 0,
			}
		)
	return get_columns(), rows, None, chart


def get_columns():
	return [
		{"label": _("Category"), "fieldname": "category", "fieldtype": "Data", "width": 160},
		{"label": _("Reason"), "fieldname": "reason", "fieldtype": "Link", "options": "CSS Downtime Reason", "width": 220},
		{"label": _("Events"), "fieldname": "events", "fieldtype": "Int", "width": 90},
		{"label": _("Hours Lost"), "fieldname": "hours_lost", "fieldtype": "Float", "width": 110},
		{"label": _("Share of Total (%)"), "fieldname": "share_percent", "fieldtype": "Percent", "width": 140},
	]
