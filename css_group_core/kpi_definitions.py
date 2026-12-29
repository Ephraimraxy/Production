"""Editable KPI definitions for the Management Dashboard.

The dashboard can calculate a fixed set of figures (the keys below). What it calls them, how they are defined,
whether lower is better, what the target is and whether they are shown is all editable in CSS KPI Definition.
Defaults are proposals written by the CSS Core team; they are added once and never overwritten.
"""

import frappe

DEFAULTS = {
	"runs": {"label": "Runs", "unit": "", "lower_is_better": 0, "target_value": None,
		"description": "Submitted manufacturing runs whose shift date is in the period."},
	"average_oee": {"label": "Average OEE", "unit": "%", "lower_is_better": 0, "target_value": 75,
		"description": "Average OEE of runs that have a validated machine rate. Runs without one are left out, not counted as zero."},
	"good_output": {"label": "Good output", "unit": "", "lower_is_better": 0, "target_value": None,
		"description": "Good finished output recorded on those runs."},
	"downtime_hours": {"label": "Downtime (hours)", "unit": "", "lower_is_better": 1, "target_value": None,
		"description": "Total recorded downtime on those runs, in hours."},
	"flagged_runs": {"label": "Flagged runs", "unit": "", "lower_is_better": 1, "target_value": 0,
		"description": "Runs the system flagged for a data-integrity problem (see the run's flag details)."},
	"unexplained_loss_percent": {"label": "Unexplained loss", "unit": "%", "lower_is_better": 1, "target_value": 2,
		"description": "Finished output not accounted for, as a share of theoretical output, across reconciliations of those runs."},
	"over_tolerance": {"label": "Reconciliations over tolerance", "unit": "", "lower_is_better": 1, "target_value": 0,
		"description": "Reconciliations whose unexplained loss is above the tolerance applied to them."},
	"overdue_maintenance": {"label": "Overdue maintenance", "unit": "", "lower_is_better": 1, "target_value": 0,
		"description": "Open maintenance events overdue by running hours or by service date."},
}
KEYS = tuple(DEFAULTS)


def ensure_default_kpis():
	"""Add any missing KPI definition. Existing ones, edited or not, are left exactly as they are."""
	if not frappe.db.exists("DocType", "CSS KPI Definition"):
		return 0
	made = 0
	for key, d in DEFAULTS.items():
		if frappe.db.exists("CSS KPI Definition", key):
			continue
		frappe.get_doc({"doctype": "CSS KPI Definition", "kpi_key": key, "is_enabled": 1, **d}).insert(ignore_permissions=True)
		made += 1
	return made


def get_definitions():
	"""Every key with its current settings. A missing or half-deleted record falls back to the default."""
	rows = {}
	if frappe.db.exists("DocType", "CSS KPI Definition"):
		rows = {r.kpi_key: r for r in frappe.get_all("CSS KPI Definition",
			fields=["kpi_key", "label", "description", "unit", "lower_is_better", "target_value", "is_enabled"])}
	out = {}
	for key, default in DEFAULTS.items():
		r = rows.get(key)
		out[key] = {
			"label": (r.label if r and r.label else default["label"]),
			"description": (r.description if r and r.description else default["description"]),
			"unit": (r.unit if r else default["unit"]) or "",
			"lower_is_better": bool(r.lower_is_better) if r else bool(default["lower_is_better"]),
			"target_value": (r.target_value if r and r.target_value not in (None, "") else None) if r else default["target_value"],
			"enabled": bool(r.is_enabled) if r else True,
		}
	return out


def target_status(value, target, lower_is_better):
	"""'met', 'missed' or None (no target or figure unknown)."""
	if value is None or target is None:
		return None
	ok = value <= target if lower_is_better else value >= target
	return "met" if ok else "missed"
