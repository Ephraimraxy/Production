"""Calculations behind the Downtime Analysis, Maintenance Due and Run Performance reports.

Everything here is a plain function: rows in, rows out. Nothing reads the database, so the
figures can be tested with made-up numbers. The report files only fetch (permission-checked)
records and call these functions.
"""

from datetime import date, datetime, timedelta

UNCATEGORISED = "Uncategorised"
HOURS_ATTENTION_STATUSES = ("Due Soon", "Overdue")
CLOSED_EVENT_STATUSES = ("Completed", "Cancelled")


def _number(value):
	"""A float from a database value; empty or unreadable values count as zero."""
	try:
		return float(value or 0)
	except (TypeError, ValueError):
		return 0.0


def _optional_number(value):
	"""A float, or None when the value is missing (so a missing figure is not read as zero)."""
	if value is None or value == "":
		return None
	try:
		return float(value)
	except (TypeError, ValueError):
		return None


def _to_date(value):
	if value is None or value == "":
		return None
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def minutes_to_hours(minutes):
	return round(_number(minutes) / 60, 2)


def percent_of(part, total):
	"""Share of a total, as a percent with two decimals. A zero total gives 0, never an error."""
	total = _number(total)
	if total <= 0:
		return 0.0
	return round(_number(part) * 100 / total, 2)


# --- Downtime analysis -----------------------------------------------------------------------


def downtime_analysis_rows(events, reason_categories):
	"""Group downtime events by reason category and reason.

	``events`` are dicts with ``cause`` and ``duration_minutes``. ``reason_categories`` maps a
	reason name to its category. A reason with no category, or one that no longer exists, is
	counted under "Uncategorised". Returns one subtotal row per category (indent 0) followed by
	one row per reason (indent 1). Biggest loss first; shares are of the grand total.
	"""
	reason_categories = reason_categories or {}
	groups = {}
	for event in events or []:
		cause = event.get("cause") or "Unspecified reason"
		category = reason_categories.get(event.get("cause")) or UNCATEGORISED
		minutes = max(_number(event.get("duration_minutes")), 0.0)
		reason = groups.setdefault(category, {}).setdefault(cause, {"events": 0, "minutes": 0.0})
		reason["events"] += 1
		reason["minutes"] += minutes

	grand_minutes = sum(r["minutes"] for reasons in groups.values() for r in reasons.values())
	category_order = sorted(
		groups,
		key=lambda c: (-sum(r["minutes"] for r in groups[c].values()), c),
	)
	rows = []
	for category in category_order:
		reasons = groups[category]
		category_minutes = sum(r["minutes"] for r in reasons.values())
		rows.append(
			{
				"category": category,
				"reason": None,
				"events": sum(r["events"] for r in reasons.values()),
				"hours_lost": minutes_to_hours(category_minutes),
				"share_percent": percent_of(category_minutes, grand_minutes),
				"indent": 0,
			}
		)
		for cause in sorted(reasons, key=lambda c: (-reasons[c]["minutes"], c)):
			rows.append(
				{
					"category": category,
					"reason": cause,
					"events": reasons[cause]["events"],
					"hours_lost": minutes_to_hours(reasons[cause]["minutes"]),
					"share_percent": percent_of(reasons[cause]["minutes"], grand_minutes),
					"indent": 1,
				}
			)
	return rows


def downtime_total_hours(events):
	return minutes_to_hours(sum(max(_number(e.get("duration_minutes")), 0.0) for e in events or []))


def downtime_chart(rows):
	"""Chart data (hours lost per category) from the category rows; None when there is nothing."""
	categories = [row for row in rows if row.get("indent") == 0]
	if not categories:
		return None
	return {
		"data": {
			"labels": [row["category"] for row in categories],
			"datasets": [{"name": "Hours lost", "values": [row["hours_lost"] for row in categories]}],
		},
		"type": "bar",
	}


# --- Maintenance due -------------------------------------------------------------------------


def is_open_event(event):
	"""True for a maintenance event that is still to be done (not completed or cancelled)."""
	status = event.get("lifecycle_status") or event.get("status")
	return status not in CLOSED_EVENT_STATUSES


def maintenance_attention(event, today, within_days):
	"""Why an event needs attention: a list of plain-language reasons (empty when it does not)."""
	today = _to_date(today)
	reasons = []
	hours_status = event.get("hours_status")
	if hours_status in HOURS_ATTENTION_STATUSES:
		reasons.append(f"Hours: {hours_status}")
	next_date = _to_date(event.get("next_service_date"))
	if next_date is not None:
		days = (next_date - today).days
		if days < 0:
			reasons.append("Date: Overdue")
		elif days <= int(within_days or 0):
			reasons.append("Date: Due Soon")
	return reasons


def repair_kpis_by_asset(events):
	"""Average minutes to start and total repair minutes per asset.

	The average counts only events where a start time was recorded (``minutes_to_start`` not
	empty); an asset with none shows no average rather than a misleading 0.
	"""
	per_asset = {}
	for event in events or []:
		asset = event.get("asset")
		if not asset:
			continue
		bucket = per_asset.setdefault(asset, {"starts": [], "repair": 0.0, "repairs": 0})
		to_start = _optional_number(event.get("minutes_to_start"))
		if to_start is not None:
			bucket["starts"].append(to_start)
		repair = _optional_number(event.get("total_repair_minutes"))
		if repair is not None:
			bucket["repair"] += repair
			bucket["repairs"] += 1
	return {
		asset: {
			"avg_minutes_to_start": round(sum(b["starts"]) / len(b["starts"]), 1) if b["starts"] else None,
			"total_repair_minutes": round(b["repair"], 1),
			"repair_events": b["repairs"],
		}
		for asset, b in per_asset.items()
	}


def maintenance_due_rows(due_events, history_events, today, within_days):
	"""One row per open event that is due by hours or by date, with its asset's repair figures.

	``due_events`` are the candidates (open events); ``history_events`` are all events used for
	the repair figures. Most urgent first: overdue by hours or date, then by next service date.
	"""
	today = _to_date(today)
	kpis = repair_kpis_by_asset(history_events)
	rows = []
	for event in due_events or []:
		if not is_open_event(event):
			continue
		reasons = maintenance_attention(event, today, within_days)
		if not reasons:
			continue
		next_date = _to_date(event.get("next_service_date"))
		asset_kpis = kpis.get(event.get("asset"), {})
		rows.append(
			{
				"asset": event.get("asset"),
				"maintenance_event": event.get("name"),
				"css_organizational_unit": event.get("css_organizational_unit"),
				"event_type": event.get("event_type"),
				"due_reason": ", ".join(reasons),
				"hours_status": event.get("hours_status") or None,
				"hours_remaining": _optional_number(event.get("hours_remaining")),
				"next_service_date": next_date,
				"days_to_due": (next_date - today).days if next_date else None,
				"avg_minutes_to_start": asset_kpis.get("avg_minutes_to_start"),
				"total_repair_minutes": asset_kpis.get("total_repair_minutes", 0.0),
			}
		)

	def urgency(row):
		overdue = "Overdue" in row["due_reason"]
		return (
			0 if overdue else 1,
			row["next_service_date"] or date.max,
			row["asset"] or "",
			row["maintenance_event"] or "",
		)

	return sorted(rows, key=urgency)


def count_overdue_events(events, today=None):
	"""Open events overdue by running hours or, when ``today`` is given, by service date (dashboard number).
	This matches the 'Overdue' reasons shown in the Maintenance Due report."""
	total = 0
	for e in events or []:
		if not is_open_event(e):
			continue
		by_hours = e.get("hours_status") == "Overdue"
		next_date = _to_date(e.get("next_service_date")) if today is not None else None
		by_date = next_date is not None and next_date < _to_date(today)
		if by_hours or by_date:
			total += 1
	return total


# --- Run performance -------------------------------------------------------------------------


def _kpis_known(run):
	"""The database stores 0 for a figure that was never calculated, so a run without a validated
	machine rate (ideal_rate_per_hour is 0) has no real OEE. Rows that do not carry the rate are trusted."""
	return "ideal_rate_per_hour" not in run or bool(run.get("ideal_rate_per_hour"))


def run_performance_rows(runs, flagged_only=False):
	"""One row per run, worst OEE first. A run with no OEE is listed last, not as zero."""
	rows = []
	for run in runs or []:
		flag_count = int(_number(run.get("integrity_flag_count")))
		if flagged_only and flag_count <= 0:
			continue
		known = _kpis_known(run)
		rows.append(
			{
				"manufacturing_run": run.get("name"),
				"shift_date": run.get("shift_date"),
				"css_organizational_unit": run.get("css_organizational_unit"),
				"workstation": run.get("workstation"),
				"availability_percent": _optional_number(run.get("availability_percent")) if known else None,
				"performance_percent": _optional_number(run.get("performance_percent")) if known else None,
				"quality_percent": _optional_number(run.get("quality_percent")) if known else None,
				"oee_percent": _optional_number(run.get("oee_percent")) if known else None,
				"units_per_operator": _optional_number(run.get("units_per_operator")),
				"downtime_hours": minutes_to_hours(run.get("total_downtime_minutes")),
				"integrity_flag_count": flag_count,
				"integrity_flags": (run.get("integrity_flags") or "").strip(),
			}
		)
	return sorted(
		rows,
		key=lambda r: (
			r["oee_percent"] is None,
			r["oee_percent"] if r["oee_percent"] is not None else 0,
			r["manufacturing_run"] or "",
		),
	)


def count_flagged_runs(runs):
	return sum(1 for r in runs or [] if int(_number(r.get("integrity_flag_count"))) > 0)


def total_downtime_hours(runs):
	return minutes_to_hours(sum(_number(r.get("total_downtime_minutes")) for r in runs or []))


def window_start(today, days):
	"""First day of a rolling window that ends today and covers ``days`` days."""
	return _to_date(today) - timedelta(days=max(int(days), 1) - 1)
