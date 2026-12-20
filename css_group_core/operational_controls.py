from datetime import timedelta
from decimal import Decimal
from math import sqrt


ZERO = Decimal("0")


def _decimal(value, label):
	number = Decimal(str(value if value is not None else 0))
	if not number.is_finite() or number < ZERO:
		raise ValueError(f"{label} must be finite and non-negative.")
	return number


def evaluate_quality_result(measured_value, minimum_value=None, maximum_value=None, result_status=None):
	measured = _decimal(measured_value, "Measured value")
	minimum = None if minimum_value is None else _decimal(minimum_value, "Minimum value")
	maximum = None if maximum_value is None else _decimal(maximum_value, "Maximum value")
	if minimum is not None and maximum is not None and minimum > maximum:
		raise ValueError("Minimum quality limit cannot exceed maximum quality limit.")

	in_range = (
		(minimum is None or measured >= minimum)
		and (maximum is None or measured <= maximum)
	)
	status = (result_status or "").strip().lower()
	if status in ("rejected", "fail", "failed", "non-conforming"):
		in_range = False
	elif status in ("accepted", "pass", "passed", "conforming"):
		in_range = True
	return {
		"within_limits": in_range,
		"release_allowed": in_range,
		"quality_status": "Accepted" if in_range else "Rejected",
	}


def calculate_repair_duration(start_datetime, end_datetime):
	if not start_datetime or not end_datetime:
		raise ValueError("Repair start and completion times are required.")
	duration = end_datetime - start_datetime
	if duration < timedelta(0):
		raise ValueError("Repair completion time cannot be before start time.")
	return {
		"duration_minutes": duration.total_seconds() / 60,
		"duration_hours": duration.total_seconds() / 3600,
	}


def calculate_repair_timeline(broke_down_at=None, started_at=None, completed_at=None):
	"""Separate the breakdown, repair start and repair finish timestamps.

	Returns minutes from breakdown to repair start, repair time, and total time out of service.
	Any value that cannot be computed yet is None. Raises ValueError for out-of-order times.
	"""
	if broke_down_at and started_at and started_at < broke_down_at:
		raise ValueError("Repair cannot start before the machine broke down.")
	if broke_down_at and completed_at and completed_at < broke_down_at:
		raise ValueError("Repair cannot be completed before the machine broke down.")
	minutes_to_start = repair_minutes = out_of_service = None
	if broke_down_at and started_at:
		minutes_to_start = (started_at - broke_down_at).total_seconds() / 60
	if started_at and completed_at:
		repair_minutes = calculate_repair_duration(started_at, completed_at)["duration_minutes"]
	if broke_down_at and completed_at:
		out_of_service = (completed_at - broke_down_at).total_seconds() / 60
	return {
		"minutes_to_start": minutes_to_start,
		"total_repair_minutes": repair_minutes,
		"total_downtime_minutes": out_of_service,
	}


def evaluate_safety_incident(severity, injury_occurred, downtime_minutes=0, evidence_count=0):
	allowed = {"low", "medium", "high", "critical"}
	severity_key = str(severity or "").strip().lower()
	if severity_key not in allowed:
		raise ValueError("Safety severity must be low, medium, high or critical.")
	downtime = _decimal(downtime_minutes, "Downtime minutes")
	evidence = int(evidence_count or 0)
	if evidence < 0:
		raise ValueError("Evidence count cannot be negative.")
	requires_investigation = (
		severity_key in ("high", "critical")
		or bool(injury_occurred)
		or downtime > ZERO
	)
	return {
		"requires_investigation": requires_investigation,
		"can_close": evidence > 0 and not requires_investigation,
		"requires_executive_review": severity_key == "critical",
	}


def calculate_inventory_replenishment(
	annual_demand,
	order_cost,
	holding_cost_per_unit,
	current_stock,
	daily_demand,
	lead_time_days,
	safety_stock=0,
):
	demand = _decimal(annual_demand, "Annual demand")
	order = _decimal(order_cost, "Order cost")
	holding = _decimal(holding_cost_per_unit, "Holding cost")
	stock = _decimal(current_stock, "Current stock")
	daily = _decimal(daily_demand, "Daily demand")
	lead = _decimal(lead_time_days, "Lead time")
	safety = _decimal(safety_stock, "Safety stock")
	if holding == ZERO:
		raise ValueError("Holding cost per unit must be greater than zero.")

	eoq = Decimal(str(sqrt(float(demand * 2 * order / holding))))
	reorder_point = daily * lead + safety
	shortage = max(reorder_point - stock, ZERO)
	return {
		"economic_order_quantity": float(eoq),
		"reorder_point": float(reorder_point),
		"reorder_required": stock <= reorder_point,
		"shortage_qty": float(shortage),
		"suggested_order_qty": float(max(eoq, shortage)),
	}


def calculate_inventory_turnover(cost_of_consumption, average_inventory_value):
	consumption = _decimal(cost_of_consumption, "Cost of consumption")
	average = _decimal(average_inventory_value, "Average inventory value")
	if average == ZERO:
		raise ValueError("Average inventory value must be greater than zero.")
	return {
		"inventory_turnover": float(consumption / average),
		"days_in_inventory": float(Decimal("365") / (consumption / average)),
	}


def calculate_workforce_performance(
	good_output,
	planned_output,
	scheduled_headcount,
	present_headcount,
	scheduled_hours,
	actual_hours,
):
	good = _decimal(good_output, "Good output")
	planned = _decimal(planned_output, "Planned output")
	scheduled = _decimal(scheduled_headcount, "Scheduled headcount")
	present = _decimal(present_headcount, "Present headcount")
	scheduled_time = _decimal(scheduled_hours, "Scheduled hours")
	actual_time = _decimal(actual_hours, "Actual hours")
	if scheduled == ZERO or scheduled_time == ZERO:
		raise ValueError("Scheduled headcount and hours must be greater than zero.")

	output_variance = good - planned
	output_attainment = (good / planned * Decimal("100")) if planned else ZERO
	attendance_rate = present / scheduled * Decimal("100")
	hour_variance = actual_time - scheduled_time
	return {
		"output_variance": float(output_variance),
		"output_attainment_percent": float(output_attainment),
		"attendance_rate_percent": float(attendance_rate),
		"hour_variance": float(hour_variance),
		"units_per_present_hour": (
			float(good / (present * actual_time))
			if present and actual_time
			else 0.0
		),
	}


def build_management_exception_summary(exceptions):
	summary = {}
	for exception in exceptions:
		exception_type = str(exception.get("exception_type") or "Unclassified")
		status = str(exception.get("resolution_status") or "Open")
		key = (exception_type, status)
		summary[key] = summary.get(key, 0) + 1
	return [
		{
			"exception_type": exception_type,
			"resolution_status": status,
			"count": count,
		}
		for (exception_type, status), count in sorted(summary.items())
	]


def calculate_energy_cost(kwh_consumed, tariff_per_kwh, good_output, operating_hours):
	kwh = _decimal(kwh_consumed, "kWh consumed")
	tariff = _decimal(tariff_per_kwh, "Tariff per kWh")
	output = _decimal(good_output, "Good output")
	hours = _decimal(operating_hours, "Operating hours")
	total_cost = kwh * tariff
	return {
		"total_energy_cost": float(total_cost),
		"cost_per_output_unit": float(total_cost / output) if output else 0.0,
		"kwh_per_output_unit": float(kwh / output) if output else 0.0,
		"kwh_per_operating_hour": float(kwh / hours) if hours else 0.0,
	}


def calculate_operating_cost(
	material_cost,
	labour_cost,
	energy_cost,
	maintenance_cost,
	good_output,
):
	costs = [
		_decimal(material_cost, "Material cost"),
		_decimal(labour_cost, "Labour cost"),
		_decimal(energy_cost, "Energy cost"),
		_decimal(maintenance_cost, "Maintenance cost"),
	]
	output = _decimal(good_output, "Good output")
	total = sum(costs, ZERO)
	return {
		"total_operating_cost": float(total),
		"cost_per_output_unit": float(total / output) if output else 0.0,
		"cost_breakdown": {
			"material": float(costs[0]),
			"labour": float(costs[1]),
			"energy": float(costs[2]),
			"maintenance": float(costs[3]),
		},
	}
