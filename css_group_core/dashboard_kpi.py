"""Calculations behind the Management Dashboard.

Plain functions: rows in, figures out. Nothing here reads the database, so every figure can be tested
with made-up numbers. A figure that cannot be known (for example OEE for a run with no validated
machine rate) is left out of an average and never counted as zero.
"""

from datetime import timedelta

from css_group_core import reports_kpi
from css_group_core.reports_kpi import _number, _to_date, percent_of

# Plain-language definitions shown on the dashboard. They are the working definitions, to be signed off by CSS.
DEFINITIONS = {
	"runs": "Submitted manufacturing runs whose shift date is in the period.",
	"oee": "Average OEE of runs that have a validated machine rate. Runs without one are left out, not counted as zero.",
	"good_output": "Good finished output recorded on those runs.",
	"downtime_hours": "Total recorded downtime on those runs, in hours.",
	"flagged_runs": "Runs the system flagged for a data-integrity problem (see the run's flag details).",
	"unexplained_loss": "Finished output not accounted for, as a share of theoretical output, across reconciliations of those runs.",
	"over_tolerance": "Reconciliations whose unexplained loss is above the tolerance applied to them.",
	"overdue_maintenance": "Open maintenance events overdue by running hours or by service date.",
}


def _average(values):
	values = [v for v in values if v is not None]
	return round(sum(values) / len(values), 2) if values else None


def week_start(day):
	day = _to_date(day)
	return day - timedelta(days=day.weekday())


def bucket_key(day, granularity):
	day = _to_date(day)
	return week_start(day) if granularity == "week" else day


def choose_granularity(from_date, to_date):
	span = (_to_date(to_date) - _to_date(from_date)).days + 1
	return "day" if span <= 14 else "week"


def previous_period(from_date, to_date):
	start, end = _to_date(from_date), _to_date(to_date)
	length = (end - start).days + 1
	return start - timedelta(days=length), start - timedelta(days=1)


def headline(runs, reconciliations, maintenance_events, today):
	"""The top-line numbers for one period."""
	perf = reports_kpi.run_performance_rows(runs)
	recon_theoretical = sum(_number(r.get("theoretical_output_qty")) for r in reconciliations or [])
	recon_unexplained = sum(_number(r.get("unexplained_output_qty")) for r in reconciliations or [])
	return {
		"runs": len(runs or []),
		"average_oee": _average([p["oee_percent"] for p in perf]),
		"good_output": round(sum(_number(r.get("good_output_qty")) for r in runs or []), 2),
		"downtime_hours": reports_kpi.total_downtime_hours(runs),
		"flagged_runs": reports_kpi.count_flagged_runs(runs),
		"unexplained_loss_percent": percent_of(recon_unexplained, recon_theoretical) if recon_theoretical else None,
		"over_tolerance": sum(1 for r in reconciliations or [] if is_over_tolerance(r)),
		"overdue_maintenance": reports_kpi.count_overdue_events(maintenance_events, today=today),
	}


def is_over_tolerance(recon):
	return _number(recon.get("unexplained_output_percent")) > _number(recon.get("applied_tolerance_percent"))


def change(now, before, lower_is_better=False):
	"""How a figure moved against the previous period: direction, amount and whether that is good."""
	if now is None or before is None:
		return {"direction": "none", "delta": None, "good": None}
	delta = round(_number(now) - _number(before), 2)
	if delta == 0:
		return {"direction": "flat", "delta": 0, "good": None}
	up = delta > 0
	return {"direction": "up" if up else "down", "delta": delta, "good": (not up) if lower_is_better else up}


def trend(runs, from_date, to_date, granularity=None):
	"""One point per day or week, including empty ones, so a gap in production shows as a gap."""
	granularity = granularity or choose_granularity(from_date, to_date)
	step = timedelta(days=7 if granularity == "week" else 1)
	start, end = _to_date(from_date), _to_date(to_date)
	keys = []
	cursor = bucket_key(start, granularity)
	while cursor <= end:
		keys.append(cursor)
		cursor += step
	grouped = {k: [] for k in keys}
	for run in runs or []:
		day = _to_date(run.get("shift_date"))
		if day is None:
			continue
		grouped.setdefault(bucket_key(day, granularity), []).append(run)
	points = []
	for key in sorted(grouped):
		bucket = grouped[key]
		perf = reports_kpi.run_performance_rows(bucket)
		points.append(
			{
				"date": key.isoformat(),
				"runs": len(bucket),
				"average_oee": _average([p["oee_percent"] for p in perf]),
				"good_output": round(sum(_number(r.get("good_output_qty")) for r in bucket), 2),
				"downtime_hours": reports_kpi.total_downtime_hours(bucket),
				"flagged_runs": reports_kpi.count_flagged_runs(bucket),
			}
		)
	return {"granularity": granularity, "points": points}


def by_unit(runs, reconciliations, units, unit_of_recon=None):
	"""One row per unit, so the groups can be compared side by side. Worst OEE first, unknown last."""
	rows = []
	for unit in units:
		unit_runs = [r for r in runs or [] if r.get("css_organizational_unit") == unit]
		unit_recons = [r for r in reconciliations or [] if r.get("css_organizational_unit") == unit]
		if not unit_runs and not unit_recons:
			continue
		perf = reports_kpi.run_performance_rows(unit_runs)
		theoretical = sum(_number(r.get("theoretical_output_qty")) for r in unit_recons)
		unexplained = sum(_number(r.get("unexplained_output_qty")) for r in unit_recons)
		rows.append(
			{
				"unit": unit,
				"runs": len(unit_runs),
				"average_oee": _average([p["oee_percent"] for p in perf]),
				"good_output": round(sum(_number(r.get("good_output_qty")) for r in unit_runs), 2),
				"downtime_hours": reports_kpi.total_downtime_hours(unit_runs),
				"flagged_runs": reports_kpi.count_flagged_runs(unit_runs),
				"unexplained_loss_percent": percent_of(unexplained, theoretical) if theoretical else None,
				"over_tolerance": sum(1 for r in unit_recons if is_over_tolerance(r)),
			}
		)
	return sorted(rows, key=lambda r: (r["average_oee"] is None, r["average_oee"] or 0, r["unit"]))


def exceptions(runs, reconciliations, maintenance_events, today, limit=50):
	"""Things that need someone's attention, each with the record to open. Most serious first."""
	items = []
	for run in runs or []:
		count = int(_number(run.get("integrity_flag_count")))
		if count > 0:
			items.append(
				{
					"severity": 2,
					"kind": "Flagged run",
					"doctype": "CSS Manufacturing Run",
					"name": run.get("name"),
					"unit": run.get("css_organizational_unit"),
					"date": str(_to_date(run.get("shift_date")) or ""),
					"detail": (run.get("integrity_flags") or "").strip() or f"{count} integrity flag(s)",
				}
			)
	for recon in reconciliations or []:
		if is_over_tolerance(recon):
			items.append(
				{
					"severity": 3,
					"kind": "Loss above tolerance",
					"doctype": "CSS Production Reconciliation",
					"name": recon.get("name"),
					"unit": recon.get("css_organizational_unit"),
					"date": "",
					"detail": "Unexplained {0}% against a tolerance of {1}%".format(
						round(_number(recon.get("unexplained_output_percent")), 2),
						round(_number(recon.get("applied_tolerance_percent")), 2),
					),
				}
			)
	for event in maintenance_events or []:
		if not reports_kpi.is_open_event(event):
			continue
		reasons = [r for r in reports_kpi.maintenance_attention(event, today, 0) if "Overdue" in r]
		if reasons:
			items.append(
				{
					"severity": 1,
					"kind": "Overdue maintenance",
					"doctype": "CSS Maintenance Event",
					"name": event.get("name"),
					"unit": event.get("css_organizational_unit"),
					"date": str(_to_date(event.get("next_service_date")) or ""),
					"detail": ", ".join(reasons),
				}
			)
	items.sort(key=lambda i: (-i["severity"], i["date"], i["name"] or ""))
	return {"total": len(items), "items": items[:limit]}
