"""Overtime, staffing advice and cost per unit. Read only, and only for what the person may read."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from css_group_core.attendance_source import resolve_attendance, get_selected_source
from css_group_core.attendance_store import _rows
from css_group_core.attendance_source import APP, RMS
from css_group_core.management import get_permitted_runs, get_permitted_unit_names, validate_report_dates
from css_group_core.operational_controls import calculate_workforce_performance

DEFAULT_STANDARD_HOURS = 8.0   # the agreed assumption: a 9 hour day with a 1 hour break
MAX_DAYS = 400
TOO_MANY, TOO_FEW = 1.15, 0.85


def standard_minutes():
	hours = frappe.db.get_single_value("CSS Attendance Settings", "standard_daily_hours")
	return (flt(hours) if hours else DEFAULT_STANDARD_HOURS) * 60


def overtime_summary(rows, standard):
	"""Pure rule. rows: [{employee, date, minutes_present}]. Overtime is the time worked beyond the standard day, per day."""
	people = defaultdict(lambda: {"days": 0, "worked": 0.0, "overtime": 0.0, "longest": 0.0, "overtime_days": 0})
	for r in rows:
		p = people[r["employee"]]
		minutes = flt(r["minutes_present"])
		p["days"] += 1
		p["worked"] += minutes
		p["longest"] = max(p["longest"], minutes)
		extra = max(minutes - standard, 0)
		p["overtime"] += extra
		if extra:
			p["overtime_days"] += 1
	out = [{"employee": e, "days": v["days"], "hours_worked": round(v["worked"] / 60, 2), "overtime_hours": round(v["overtime"] / 60, 2),
		"overtime_days": v["overtime_days"], "longest_day_hours": round(v["longest"] / 60, 2)} for e, v in people.items()]
	return sorted(out, key=lambda r: (-r["overtime_hours"], r["employee"]))


def overtime_rows(from_date, to_date):
	source = get_selected_source()
	tolerance = frappe.db.get_single_value("CSS Attendance Settings", "mismatch_tolerance_minutes") or 15
	result = resolve_attendance(source, _rows(RMS, from_date, to_date), _rows(APP, from_date, to_date), tolerance)
	return overtime_summary(result["rows"], standard_minutes()), source


def staffing_advice(average_actual, required):
	"""Pure rule: is the crew bigger or smaller than the machine needs?"""
	required, average_actual = flt(required), flt(average_actual)
	if required <= 0:
		return "Set operators needed"
	ratio = average_actual / required
	if ratio > TOO_MANY:
		return "More people than needed"
	if ratio < TOO_FEW:
		return "Fewer people than needed"
	return "About right"


def _required_operators(company):
	rows = frappe.get_all("CSS Machine Capacity Profile", filters={"company": company, "docstatus": 1, "is_active": 1},
		fields=["workstation", "required_operators_per_shift"], order_by="valid_from desc")
	out = {}
	for r in rows:
		out.setdefault(r.workstation, r.required_operators_per_shift)
	return out


def staffing_rows(company, from_date, to_date):
	if not frappe.has_permission("CSS Manufacturing Run", "read"):
		frappe.throw(_("You do not have access to production runs."), frappe.PermissionError)
	filters = frappe._dict(company=company, from_date=from_date, to_date=to_date)
	validate_report_dates(filters)
	if (getdate(to_date) - getdate(from_date)).days + 1 > MAX_DAYS:
		frappe.throw(_("Choose a period of {0} days or less.").format(MAX_DAYS))
	runs = get_permitted_runs(company, get_permitted_unit_names(company), from_date, to_date,
		["workstation", "actual_operator_count", "good_output_qty", "planned_qty", "actual_time_in_minutes"])
	required = _required_operators(company)
	grouped = defaultdict(list)
	for r in runs:
		grouped[r.workstation or "-"].append(r)
	rows = []
	for workstation, items in sorted(grouped.items()):
		n = len(items)
		avg_crew = sum(flt(i.actual_operator_count) for i in items) / n
		good = sum(flt(i.good_output_qty) for i in items)
		planned = sum(flt(i.planned_qty) for i in items)
		hours = sum(flt(i.actual_time_in_minutes) for i in items) / 60
		need = required.get(workstation)
		row = {"workstation": workstation, "runs": n, "average_crew": round(avg_crew, 1), "operators_needed": flt(need),
			"advice": staffing_advice(avg_crew, need), "good_output": good, "planned_output": planned}
		if need and hours and avg_crew:
			perf = calculate_workforce_performance(good, planned, need, avg_crew, hours, hours)
			row.update(attainment=round(perf["output_attainment_percent"], 1), crew_vs_needed=round(perf["attendance_rate_percent"], 1),
				per_person_hour=round(perf["units_per_present_hour"], 2))
		rows.append(row)
	return rows


def cost_rows(company, from_date, to_date):
	"""Energy cost per unit produced, from the energy readings. Materials, labour and repairs are not costed here:
	the system holds no cost rates for them, and they are never guessed."""
	filters = frappe._dict(company=company, from_date=from_date, to_date=to_date)
	validate_report_dates(filters)
	readings = frappe.get_list("CSS Energy Reading", filters={"company": company, "reading_date": ["between", [from_date, to_date]]},
		fields=["css_organizational_unit", "total_energy_cost", "good_output_qty", "total_kwh"], limit_page_length=5000)
	grouped = defaultdict(lambda: {"cost": 0.0, "output": 0.0, "kwh": 0.0, "days": 0})
	for r in readings:
		g = grouped[r.css_organizational_unit or "-"]
		g["cost"] += flt(r.total_energy_cost)
		g["output"] += flt(r.good_output_qty)
		g["kwh"] += flt(r.total_kwh)
		g["days"] += 1
	return [{"unit": u, "days": g["days"], "energy_cost": round(g["cost"], 2), "good_output": g["output"], "kwh": round(g["kwh"], 1),
		"energy_cost_per_unit": round(g["cost"] / g["output"], 4) if g["output"] else None} for u, g in sorted(grouped.items())]
