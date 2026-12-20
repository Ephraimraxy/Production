from datetime import timedelta
from decimal import Decimal
from math import isfinite


ZERO = Decimal("0")


def _decimal(value, label):
	number = Decimal(str(value if value is not None else 0))
	if not number.is_finite() or number < ZERO:
		raise ValueError(f"{label} must be finite and non-negative.")
	return number


def calculate_oee(planned_minutes, downtime_minutes, ideal_rate, actual_qty, good_qty):
	planned = _decimal(planned_minutes, "Planned minutes")
	downtime = _decimal(downtime_minutes, "Downtime minutes")
	rate = _decimal(ideal_rate, "Ideal rate")
	actual = _decimal(actual_qty, "Actual quantity")
	good = _decimal(good_qty, "Good quantity")
	if planned == ZERO:
		raise ValueError("Planned minutes must be greater than zero.")
	if downtime > planned:
		raise ValueError("Downtime cannot exceed planned minutes.")
	if good > actual:
		raise ValueError("Good quantity cannot exceed actual quantity.")

	running = planned - downtime
	availability = running / planned
	performance = (actual / (running * rate)) if running and rate else ZERO
	quality = (good / actual) if actual else ZERO
	oee = availability * performance * quality
	return {
		"availability_percent": float(availability * Decimal("100")),
		"performance_percent": float(performance * Decimal("100")),
		"quality_percent": float(quality * Decimal("100")),
		"oee_percent": float(oee * Decimal("100")),
		"performance_over_100": performance > Decimal("1"),
	}


def calculate_next_maintenance(
	last_date,
	cycle_days=0,
	meter_last=0,
	meter_interval=0,
	meter_current=0,
	current_date=None,
):
	cycle_days = int(cycle_days)
	meter_last = float(meter_last or 0)
	meter_interval = float(meter_interval or 0)
	meter_current = float(meter_current or 0)
	if (
		cycle_days < 0
		or any(
			not isfinite(value) or value < 0
			for value in (meter_last, meter_interval, meter_current)
		)
	):
		raise ValueError("Maintenance values must be valid and non-negative.")
	if cycle_days and last_date is None:
		raise ValueError("Last maintenance date is required when a date cycle is configured.")
	next_date = last_date + timedelta(days=cycle_days) if cycle_days else None
	next_meter = meter_last + meter_interval if meter_interval else None
	meter_due = bool(next_meter is not None and meter_current >= next_meter)
	date_due = bool(next_date is not None and current_date is not None and next_date <= current_date)
	return {
		"next_date": next_date,
		"next_meter": next_meter,
		"meter_due": meter_due,
		"date_due": date_due,
	}


def calculate_operator_productivity(actual_qty, operator_count, shift_hours):
	actual = _decimal(actual_qty, "Actual quantity")
	operators = _decimal(operator_count, "Operator count")
	hours = _decimal(shift_hours, "Shift hours")
	if operators == ZERO or hours == ZERO:
		raise ValueError("Operator count and shift hours must be greater than zero.")
	return {
		"units_per_operator": float(actual / operators),
		"units_per_operator_hour": float(actual / operators / hours),
	}


def calculate_production_flags(
	raw_used, required_per_unit, produced, wip, damaged, waste, loss_tolerance_percent
):
	# Deprecated: this removes damage and waste from the theoretical output and then subtracts
	# output again, which can double-count losses. The reconciliation engine
	# (manufacturing.reconcile_outputs) uses the accounted-output model and is the source of truth.
	# Kept only for backward compatibility with callers and tests.
	used = _decimal(raw_used, "Raw material used")
	rate = _decimal(required_per_unit, "Required raw material per unit")
	produced_qty = _decimal(produced, "Produced quantity")
	wip_qty = _decimal(wip, "Work in progress")
	damaged_qty = _decimal(damaged, "Damaged quantity")
	waste_qty = _decimal(waste, "Waste quantity")
	tolerance = _decimal(loss_tolerance_percent, "Loss tolerance")
	if rate == ZERO:
		raise ValueError("Required raw material per unit must be greater than zero.")

	theoretical = used / rate
	adjusted = theoretical - damaged_qty - waste_qty
	loss = adjusted - produced_qty - wip_qty
	loss_percent = (loss / adjusted * Decimal("100")) if adjusted > ZERO else Decimal("0")
	return {
		"expected_output_qty": float(theoretical),
		"adjusted_expected_qty": float(adjusted),
		"loss_qty": float(loss),
		"loss_percent": float(loss_percent),
		"raw_balance_closes": loss == ZERO,
		"loss_above_tolerance": loss_percent > tolerance,
		"negative_adjusted_output": adjusted < ZERO,
	}


def validate_safety_checklist(ppe_checked, first_aid_available, fire_extinguisher_available):
	return {
		"ppe_complete": bool(ppe_checked),
		"first_aid_available": bool(first_aid_available),
		"fire_extinguisher_available": bool(fire_extinguisher_available),
		"ready": all((ppe_checked, first_aid_available, fire_extinguisher_available)),
	}


def build_run_kpis(
	actual_start,
	actual_end,
	downtime_minutes,
	rate_per_hour,
	actual_qty,
	good_qty,
	operator_count,
):
	"""Performance figures for one manufacturing run. Informational only: never blocks a record.

	Planned time is the Job Card window; labour hours use that same window. Returns a dict with the
	KPI values (or None for ones that cannot be computed) and a plain-language ``note``.
	"""
	empty = {
		"ideal_rate_per_hour": None,
		"availability_percent": None,
		"performance_percent": None,
		"quality_percent": None,
		"oee_percent": None,
		"units_per_operator": None,
		"units_per_operator_hour": None,
	}
	notes = []
	if not actual_start or not actual_end:
		return {**empty, "note": "No Job Card time window recorded."}
	planned_minutes = (actual_end - actual_start).total_seconds() / 60
	if planned_minutes <= 0:
		return {**empty, "note": "The Job Card time window is empty."}

	result = dict(empty)
	try:
		if operator_count and float(operator_count) > 0:
			productivity = calculate_operator_productivity(
				actual_qty or 0, operator_count, planned_minutes / 60
			)
			result["units_per_operator"] = productivity["units_per_operator"]
			result["units_per_operator_hour"] = productivity["units_per_operator_hour"]
		else:
			notes.append("No operator count: productivity per operator not calculated.")
	except ValueError as error:
		notes.append(str(error))

	if not rate_per_hour or float(rate_per_hour) <= 0:
		notes.append("No approved capacity profile found: OEE not calculated.")
	else:
		result["ideal_rate_per_hour"] = float(rate_per_hour)
		try:
			oee = calculate_oee(
				planned_minutes,
				downtime_minutes or 0,
				float(rate_per_hour) / 60,
				actual_qty or 0,
				good_qty or 0,
			)
			result["availability_percent"] = oee["availability_percent"]
			result["performance_percent"] = oee["performance_percent"]
			result["quality_percent"] = oee["quality_percent"]
			result["oee_percent"] = oee["oee_percent"]
			if oee["performance_over_100"]:
				notes.append(
					"Performance is above 100%: check the validated rate or the recorded quantity."
				)
		except ValueError as error:
			notes.append(f"OEE not calculated: {error}")
	result["note"] = " ".join(notes) if notes else ""
	return result
