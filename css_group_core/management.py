import frappe
from frappe import _
from frappe.utils import getdate

from css_group_core import reports_kpi
from css_group_core.quality import get_all_permitted_rows


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	unit_filter = {"company": filters.company}
	if filters.get("css_organizational_unit"):
		unit_filter["name"] = filters.css_organizational_unit
	units = get_all_permitted_rows(
		"CSS Organizational Unit",
		unit_filter,
		["name"],
	)
	unit_names = [row.name for row in units]
	if not unit_names:
		return get_columns(), []

	base = {
		"company": filters.company,
		"css_organizational_unit": ["in", unit_names],
		"docstatus": 1,
	}

	runs = get_all_permitted_rows(
		"CSS Manufacturing Run",
		{
			**base,
			"shift_date": ["between", [filters.from_date, filters.to_date]],
		},
		[
			"name",
			"planned_qty",
			"actual_completed_qty",
			"good_output_qty",
			"damaged_output_qty",
			"oee_percent",
			"ideal_rate_per_hour",
			"total_downtime_minutes",
			"integrity_flag_count",
			"css_organizational_unit",
		],
	)
	downtime_by_category = get_downtime_by_category([run.name for run in runs])
	reconciliations = get_all_permitted_rows(
		"CSS Production Reconciliation",
		{
			**base,
		},
		[
			"name",
			"production_run",
			"unexplained_output_qty",
			"unexplained_output_percent",
			"css_organizational_unit",
		],
	)
	filtered_reconciliations = []
	for reconciliation in reconciliations:
		reconciliation_doc = frappe.get_doc(
			"CSS Production Reconciliation",
			reconciliation.name,
		)
		reconciliation_doc.check_permission("read")
		run = frappe.db.get_value(
			"CSS Manufacturing Run",
			reconciliation.production_run,
			["shift_date", "name"],
			as_dict=True,
		)
		if run and getdate(filters.from_date) <= getdate(run.shift_date) <= getdate(filters.to_date):
			reconciliation.unresolved_exception_count = sum(
				1
				for exception in reconciliation_doc.exceptions
				if str(getattr(exception, "resolution_status", "Open")) != "Resolved"
			)
			reconciliation.manufacturing_run = reconciliation.production_run
			reconciliation.loss_qty = reconciliation.unexplained_output_qty
			reconciliation.loss_percent = reconciliation.unexplained_output_percent
			filtered_reconciliations.append(reconciliation)
	reconciliations = filtered_reconciliations
	inspections = get_all_permitted_rows(
		"Quality Inspection",
		{
			"company": filters.company,
			"css_organizational_unit": ["in", unit_names],
			"docstatus": 1,
			"report_date": ["between", [filters.from_date, filters.to_date]],
		},
		["name", "status", "inspection_type", "css_organizational_unit"],
	)
	maintenance = get_all_permitted_rows(
		"CSS Maintenance Event",
		{
			**base,
			"started_at": [
				"between",
				[f"{filters.from_date} 00:00:00", f"{filters.to_date} 23:59:59"],
			],
		},
		["name", "asset", "status", "lifecycle_status", "css_organizational_unit"],
	)
	safety_inspections = get_all_permitted_rows(
		"CSS Safety Inspection",
		{
			**base,
			"inspection_date": [
				"between",
				[f"{filters.from_date} 00:00:00", f"{filters.to_date} 23:59:59"],
			],
		},
		["name", "readiness_status", "css_organizational_unit"],
	)
	safety_incidents = get_all_permitted_rows(
		"CSS Safety Incident",
		{
			**base,
			"occurred_at": [
				"between",
				[f"{filters.from_date} 00:00:00", f"{filters.to_date} 23:59:59"],
			],
		},
		[
			"name",
			"severity",
			"status",
			"lifecycle_status",
			"requires_investigation",
			"css_organizational_unit",
		],
	)

	return get_columns(), build_rows(
		runs,
		reconciliations,
		inspections,
		maintenance,
		safety_inspections,
		safety_incidents,
		downtime_by_category,
	)


def get_downtime_by_category(run_names):
	"""Minutes of downtime per reason category for the given (already permission-checked) runs."""
	if not run_names:
		return {}
	rows = frappe.get_all(
		"CSS Manufacturing Run Downtime",
		filters={"parent": ["in", run_names], "parenttype": "CSS Manufacturing Run"},
		fields=["cause", "duration_minutes"],
		ignore_permissions=True,
	)
	categories = {
		row.name: row.category
		for row in frappe.get_all("CSS Downtime Reason", fields=["name", "category"], ignore_permissions=True)
	}
	totals = {}
	for row in rows:
		key = categories.get(row.cause) or "Uncategorised"
		totals[key] = totals.get(key, 0.0) + float(row.duration_minutes or 0)
	return totals


def validate_filters(filters):
	if isinstance(filters, dict):
		filters = frappe._dict(filters)
	if not filters.get("company") or not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw(_("Company, From Date, and To Date are required."))
	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date."))


def build_rows(
	runs,
	reconciliations,
	inspections,
	maintenance,
	safety_inspections,
	safety_incidents,
	downtime_by_category=None,
):
	rows = []

	planned = sum(float(row.planned_qty or 0) for row in runs)
	actual = sum(float(row.actual_completed_qty or 0) for row in runs)
	good = sum(float(row.good_output_qty or 0) for row in runs)
	damaged = sum(float(row.damaged_output_qty or 0) for row in runs)
	rows.append(
		{
			"metric": _("Manufacturing Summary"),
			"total": len(runs),
			"planned_qty": planned,
			"actual_qty": actual,
			"good_qty": good,
			"damaged_qty": damaged,
			"attainment_percent": round(good * 100 / planned, 2) if planned else 0,
		}
	)
	# A stored 0 means "never calculated" unless a machine rate was known; a real 0% still counts.
	oee_values = [
		float(r.oee_percent)
		for r in runs
		if getattr(r, "oee_percent", None) or getattr(r, "ideal_rate_per_hour", None)
	]
	flagged = [r for r in runs if int(getattr(r, "integrity_flag_count", 0) or 0) > 0]
	downtime_minutes = sum(float(getattr(r, "total_downtime_minutes", 0) or 0) for r in runs)
	rows.append(
		{
			"metric": _("Performance Summary"),
			"total": len(oee_values),
			"exceptions": len(flagged),
			"downtime_hours": round(downtime_minutes / 60, 2),
			"average_oee_percent": round(sum(oee_values) / len(oee_values), 2) if oee_values else 0,
		}
	)
	for category, minutes in sorted((downtime_by_category or {}).items()):
		rows.append(
			{
				"metric": _("Downtime By Category"),
				"inspection_type": category,
				"downtime_hours": round(minutes / 60, 2),
			}
		)
	for run in runs:
		rows.append(
			{
				"metric": _("Submitted Manufacturing Run"),
				"manufacturing_run": run.name,
				"planned_qty": float(run.planned_qty or 0),
				"actual_qty": float(run.actual_completed_qty or 0),
				"good_qty": float(run.good_output_qty or 0),
				"damaged_qty": float(run.damaged_output_qty or 0),
			}
		)

	unresolved_reconciliation = [
		row for row in reconciliations if int(row.unresolved_exception_count or 0) > 0
	]
	rows.append(
		{
			"metric": _("Production Reconciliations"),
			"total": len(reconciliations),
			"exceptions": len(unresolved_reconciliation),
		}
	)
	for reconciliation in reconciliations:
		rows.append(
			{
				"metric": _("Production Reconciliation"),
				"reconciliation": reconciliation.name,
				"manufacturing_run": reconciliation.manufacturing_run,
				"exceptions": int(reconciliation.unresolved_exception_count or 0),
				"loss_qty": float(reconciliation.loss_qty or 0),
				"loss_percent": float(reconciliation.loss_percent or 0),
			}
		)

	rejected_inspections = [row for row in inspections if row.status == "Rejected"]
	rows.append(
		{
			"metric": _("Quality Inspections"),
			"total": len(inspections),
			"exceptions": len(rejected_inspections),
			"rejection_rate_percent": (
				round(len(rejected_inspections) * 100 / len(inspections), 2)
				if inspections
				else 0
			),
		}
	)
	for inspection in rejected_inspections:
		rows.append(
			{
				"metric": _("Rejected Quality Inspection"),
				"quality_inspection": inspection.name,
				"inspection_type": inspection.inspection_type,
			}
		)

	rows.append(
		{
			"metric": _("Maintenance Events"),
			"total": len(maintenance),
			"exceptions": sum(
				1
				for row in maintenance
				if (row.get("lifecycle_status") or row.status) in ("Open", "In Progress", "Planned")
			),
		}
	)
	for event in maintenance:
		rows.append(
			{
				"metric": _("Maintenance Event"),
				"maintenance_event": event.name,
				"asset": event.asset,
			}
		)

	not_ready = [row for row in safety_inspections if row.readiness_status != "Ready"]
	open_investigations = [
		row
		for row in safety_incidents
		if int(row.requires_investigation or 0)
		and (row.get("lifecycle_status") or row.status) not in ("Closed", "Cancelled")
	]
	unclosed_incidents = [
		row
		for row in safety_incidents
		if (row.get("lifecycle_status") or row.status) not in ("Closed", "Cancelled")
	]
	rows.append(
		{
			"metric": _("Safety Summary"),
			"total": len(safety_inspections),
			"exceptions": len(not_ready) + len(unclosed_incidents),
			"open_investigations": len(open_investigations),
		}
	)
	for inspection in not_ready:
		rows.append(
			{
				"metric": _("Safety Inspection Not Ready"),
				"safety_inspection": inspection.name,
			}
		)
	for incident in safety_incidents:
		is_open_investigation = (
			int(incident.requires_investigation or 0)
			and (incident.get("lifecycle_status") or incident.status) not in ("Closed", "Cancelled")
		)
		rows.append(
			{
				"metric": _("Safety Incident"),
				"safety_incident": incident.name,
				"severity": incident.severity,
				"open_investigations": int(bool(is_open_investigation)),
			}
		)

	return rows


def get_columns():
	return [
		{"label": _("Metric"), "fieldname": "metric", "fieldtype": "Data", "width": 220},
		{"label": _("Total"), "fieldname": "total", "fieldtype": "Int", "width": 90},
		{"label": _("Exceptions"), "fieldname": "exceptions", "fieldtype": "Int", "width": 100},
		{"label": _("Planned Qty"), "fieldname": "planned_qty", "fieldtype": "Float", "width": 110},
		{"label": _("Actual Qty"), "fieldname": "actual_qty", "fieldtype": "Float", "width": 110},
		{"label": _("Good Qty"), "fieldname": "good_qty", "fieldtype": "Float", "width": 100},
		{"label": _("Damaged Qty"), "fieldname": "damaged_qty", "fieldtype": "Float", "width": 100},
		{"label": _("Attainment (%)"), "fieldname": "attainment_percent", "fieldtype": "Percent", "width": 130},
		{"label": _("Average OEE (%)"), "fieldname": "average_oee_percent", "fieldtype": "Percent", "width": 130},
		{"label": _("Downtime (hours)"), "fieldname": "downtime_hours", "fieldtype": "Float", "width": 130},
		{"label": _("Loss Qty"), "fieldname": "loss_qty", "fieldtype": "Float", "width": 100},
		{"label": _("Loss (%)"), "fieldname": "loss_percent", "fieldtype": "Percent", "width": 100},
		{"label": _("Rejection Rate (%)"), "fieldname": "rejection_rate_percent", "fieldtype": "Percent", "width": 140},
		{"label": _("Open Investigations"), "fieldname": "open_investigations", "fieldtype": "Int", "width": 150},
		{"label": _("Manufacturing Run"), "fieldname": "manufacturing_run", "fieldtype": "Link", "options": "CSS Manufacturing Run", "width": 170},
		{"label": _("Reconciliation"), "fieldname": "reconciliation", "fieldtype": "Link", "options": "CSS Production Reconciliation", "width": 180},
		{"label": _("Quality Inspection"), "fieldname": "quality_inspection", "fieldtype": "Link", "options": "Quality Inspection", "width": 170},
		{"label": _("Inspection Type"), "fieldname": "inspection_type", "fieldtype": "Data", "width": 130},
		{"label": _("Maintenance Event"), "fieldname": "maintenance_event", "fieldtype": "Link", "options": "CSS Maintenance Event", "width": 170},
		{"label": _("Asset"), "fieldname": "asset", "fieldtype": "Link", "options": "Asset", "width": 150},
		{"label": _("Safety Inspection"), "fieldname": "safety_inspection", "fieldtype": "Link", "options": "CSS Safety Inspection", "width": 170},
		{"label": _("Safety Incident"), "fieldname": "safety_incident", "fieldtype": "Link", "options": "CSS Safety Incident", "width": 170},
		{"label": _("Severity"), "fieldname": "severity", "fieldtype": "Data", "width": 100},
	]


# --- Reports and dashboard numbers built on reports_kpi (calculations live there) -------------


def get_permitted_unit_names(company, unit=None):
	"""Organizational units of a company that the current user may read (optionally just one)."""
	unit_filter = {"company": company}
	if unit:
		unit_filter["name"] = unit
	return [row.name for row in get_all_permitted_rows("CSS Organizational Unit", unit_filter, ["name"])]


def validate_report_dates(filters):
	if not filters.get("company") or not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw(_("Company, From Date, and To Date are required."))
	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date."))


def get_permitted_runs(company, unit_names, from_date, to_date, fields):
	"""Submitted manufacturing runs in the date range, read through the permission rules."""
	if not unit_names:
		return []
	return get_all_permitted_rows(
		"CSS Manufacturing Run",
		{
			"company": company,
			"css_organizational_unit": ["in", unit_names],
			"docstatus": 1,
			"shift_date": ["between", [from_date, to_date]],
		},
		fields,
	)


def get_downtime_events(run_names):
	"""Downtime rows of runs that were already permission-checked by the caller."""
	if not run_names:
		return []
	return frappe.get_all(
		"CSS Manufacturing Run Downtime",
		filters={"parent": ["in", run_names], "parenttype": "CSS Manufacturing Run"},
		fields=["cause", "duration_minutes"],
		ignore_permissions=True,
	)


def get_reason_categories():
	return {
		row.name: row.category
		for row in frappe.get_all("CSS Downtime Reason", fields=["name", "category"], ignore_permissions=True)
	}


MAINTENANCE_FIELDS = [
	"name",
	"asset",
	"css_organizational_unit",
	"event_type",
	"lifecycle_status",
	"status",
	"hours_status",
	"hours_remaining",
	"next_service_date",
	"minutes_to_start",
	"total_repair_minutes",
]


def get_permitted_maintenance_events(company, unit_names):
	"""Maintenance events that are not cancelled, read through the permission rules."""
	if not unit_names:
		return []
	return get_all_permitted_rows(
		"CSS Maintenance Event",
		{
			"company": company,
			"css_organizational_unit": ["in", unit_names],
			"docstatus": ["<", 2],
		},
		MAINTENANCE_FIELDS,
	)


def _card_runs(fields):
	"""Runs of the last 30 days for the dashboard numbers, limited to what the user may read."""
	today = getdate()
	rows = get_all_permitted_rows(
		"CSS Manufacturing Run",
		{"docstatus": 1, "shift_date": ["between", [reports_kpi.window_start(today, 30), today]]},
		fields,
	)
	return rows


@frappe.whitelist()
def get_overdue_maintenance_count(filters=None):
	events = get_all_permitted_rows(
		"CSS Maintenance Event",
		{"docstatus": ["<", 2]},
		["name", "lifecycle_status", "status", "hours_status", "next_service_date"],
	)
	return {"value": reports_kpi.count_overdue_events(events, today=getdate()), "fieldtype": "Int"}


@frappe.whitelist()
def get_flagged_runs_count(filters=None):
	runs = _card_runs(["name", "integrity_flag_count"])
	return {"value": reports_kpi.count_flagged_runs(runs), "fieldtype": "Int"}


@frappe.whitelist()
def get_downtime_hours_last_30_days(filters=None):
	runs = _card_runs(["name", "total_downtime_minutes"])
	return {"value": reports_kpi.total_downtime_hours(runs), "fieldtype": "Float"}
