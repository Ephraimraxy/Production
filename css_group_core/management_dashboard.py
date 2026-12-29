"""Server side of the Management Dashboard page: reads only what the signed-in user may read."""

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from css_group_core import dashboard_kpi, kpi_definitions
from css_group_core.management import (
	MAINTENANCE_FIELDS,
	get_permitted_maintenance_events,
	get_permitted_runs,
	get_permitted_unit_names,
	validate_report_dates,
)
from css_group_core.quality import get_all_permitted_rows

RUN_FIELDS = [
	"name", "shift_date", "css_organizational_unit", "workstation", "availability_percent", "performance_percent",
	"quality_percent", "oee_percent", "ideal_rate_per_hour", "units_per_operator", "total_downtime_minutes",
	"integrity_flag_count", "integrity_flags", "good_output_qty",
]
RECON_FIELDS = [
	"name", "production_run", "css_organizational_unit", "theoretical_output_qty", "unexplained_output_qty",
	"unexplained_output_percent", "applied_tolerance_percent", "status",
]
MAX_DAYS = 400


def _reconciliations(company, unit_names, run_names):
	if not run_names:
		return []
	return get_all_permitted_rows(
		"CSS Production Reconciliation",
		{"company": company, "css_organizational_unit": ["in", unit_names], "production_run": ["in", run_names], "docstatus": ["<", 2]},
		RECON_FIELDS,
	)


def _period(company, unit_names, from_date, to_date, today, unit):
	runs = get_permitted_runs(company, unit_names, from_date, to_date, RUN_FIELDS)
	recons = _reconciliations(company, unit_names, [r.name for r in runs])
	return runs, recons


@frappe.whitelist()
def get_dashboard(company, from_date=None, to_date=None, css_organizational_unit=None):
	if not frappe.has_permission("CSS Manufacturing Run", "read"):
		frappe.throw(_("You do not have access to the Management Dashboard."), frappe.PermissionError)
	today = getdate(nowdate())
	to_date = getdate(to_date) if to_date else today
	from_date = getdate(from_date) if from_date else add_days(to_date, -29)
	filters = frappe._dict(company=company, from_date=from_date, to_date=to_date)
	validate_report_dates(filters)
	if (to_date - from_date).days + 1 > MAX_DAYS:
		frappe.throw(_("Choose a period of {0} days or less.").format(MAX_DAYS))

	unit_names = get_permitted_unit_names(company, css_organizational_unit)
	runs, recons = _period(company, unit_names, from_date, to_date, today, css_organizational_unit)
	events = get_permitted_maintenance_events(company, unit_names)

	prev_from, prev_to = dashboard_kpi.previous_period(from_date, to_date)
	prev_runs, prev_recons = _period(company, unit_names, prev_from, prev_to, today, css_organizational_unit)

	now = dashboard_kpi.headline(runs, recons, events, today)
	before = dashboard_kpi.headline(prev_runs, prev_recons, events, prev_to)
	defs = kpi_definitions.get_definitions()
	changes = {k: dashboard_kpi.change(now[k], before.get(k), defs[k]["lower_is_better"]) for k in now if k != "overdue_maintenance"}
	tiles = [
		{"key": k, "label": d["label"], "description": d["description"], "unit": d["unit"], "target": d["target_value"],
			"status": kpi_definitions.target_status(now.get(k), d["target_value"], d["lower_is_better"])}
		for k, d in defs.items() if d["enabled"] and k in now
	]

	return {
		"company": company,
		"from_date": str(from_date),
		"to_date": str(to_date),
		"previous": {"from_date": str(prev_from), "to_date": str(prev_to)},
		"headline": now,
		"tiles": tiles,
		"changes": changes,
		"trend": dashboard_kpi.trend(runs, from_date, to_date),
		"units": dashboard_kpi.by_unit(runs, recons, unit_names),
		"exceptions": dashboard_kpi.exceptions(runs, recons, events, today),
		"definitions": {k: d["description"] for k, d in defs.items()},
	}
