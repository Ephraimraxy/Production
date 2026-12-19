from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal


ZERO = Decimal("0")


def _decimal(value):
	return Decimal(str(value if value is not None else 0))


def calculate_shift_capacity(
	shift_hours,
	machine_rate_per_hour,
	machine_availability_percent,
	operator_rate_per_hour,
	available_operators,
):
	hours = _decimal(shift_hours)
	machine_rate = _decimal(machine_rate_per_hour)
	machine_availability = _decimal(machine_availability_percent)
	operator_rate = _decimal(operator_rate_per_hour)
	operators = _decimal(available_operators)

	if not all(
		value.is_finite()
		for value in (hours, machine_rate, machine_availability, operator_rate, operators)
	):
		raise ValueError("Shift hours, rates and operator availability must be finite values.")
	if hours < ZERO or machine_rate < ZERO or operator_rate < ZERO or operators < ZERO:
		raise ValueError("Shift hours, rates and operator availability cannot be negative.")
	if not ZERO <= machine_availability <= Decimal("100"):
		raise ValueError("Machine availability must be between 0 and 100 percent.")

	machine_capacity = hours * machine_rate * machine_availability / Decimal("100")
	workforce_capacity = hours * operator_rate * operators
	return {
		"machine_capacity_qty": float(machine_capacity),
		"workforce_capacity_qty": float(workforce_capacity),
		"effective_capacity_qty": float(min(machine_capacity, workforce_capacity)),
	}


def allocate_shift_quantities(target_qty, capacities):
	target = _decimal(target_qty)
	capacity_values = [_decimal(value) for value in capacities]
	if not target.is_finite() or any(not capacity.is_finite() for capacity in capacity_values):
		raise ValueError("Target and shift capacities must be finite values.")
	if target < ZERO or any(capacity < ZERO for capacity in capacity_values):
		raise ValueError("Target and shift capacities cannot be negative.")

	total_capacity = sum(capacity_values, ZERO)
	allocated_total = min(target, total_capacity)
	allocations = [ZERO for _ in capacity_values]
	targets = [ZERO for _ in capacity_values]

	if target > ZERO and total_capacity > ZERO:
		active = [index for index, capacity in enumerate(capacity_values) if capacity > ZERO]
		remaining_target = target
		for position, index in enumerate(active):
			if position == len(active) - 1:
				share = remaining_target
			else:
				share = target * capacity_values[index] / total_capacity
				share = min(max(share, ZERO), remaining_target)
			targets[index] = share
			remaining_target -= share

	if allocated_total > ZERO and total_capacity > ZERO:
		remaining = allocated_total
		active = [index for index, capacity in enumerate(capacity_values) if capacity > ZERO]
		for position, index in enumerate(active):
			if position == len(active) - 1:
				share = remaining
			else:
				share = allocated_total * capacity_values[index] / total_capacity
				share = min(share, capacity_values[index], remaining)
			allocations[index] = share
			remaining -= share

	actual_allocated = sum(allocations, ZERO)
	return {
		"allocated_qty": float(actual_allocated),
		"capacity_qty": float(total_capacity),
		"shortfall_qty": float(max(target - actual_allocated, ZERO)),
		"shift_quantities": [float(value) for value in allocations],
		"shift_targets": [float(value) for value in targets],
	}


def calculate_material_capacity(target_qty, materials):
	target = _decimal(target_qty)
	if not target.is_finite() or target < ZERO:
		raise ValueError("Target quantity must be finite and non-negative.")

	combined = {}
	for material in materials:
		key = (material["item_code"], material["stock_uom"])
		per_unit = _decimal(material["required_per_unit"])
		available = _decimal(material["available_qty"])
		if not per_unit.is_finite() or not available.is_finite():
			raise ValueError("Material requirements and availability must be finite values.")
		if per_unit <= ZERO:
			raise ValueError("Material requirement per unit must be greater than zero.")
		if key in combined:
			if combined[key]["available_qty"] != available:
				raise ValueError("Availability must be consistent for duplicate material rows.")
			combined[key]["required_per_unit"] += per_unit
		else:
			combined[key] = {"required_per_unit": per_unit, "available_qty": available}

	capacities = []
	rows = []
	for (item_code, stock_uom), requirement in combined.items():
		per_unit = requirement["required_per_unit"]
		available = requirement["available_qty"]
		available = max(available, ZERO)

		capacities.append(available / per_unit)
		required = per_unit * target
		rows.append(
			{
				"item_code": item_code,
				"stock_uom": stock_uom,
				"required_per_unit": float(per_unit),
				"required_qty": float(required),
				"available_qty": float(available),
				"shortage_qty": float(max(required - available, ZERO)),
			}
		)

	return {
		"feasible_qty": float(min([target, *capacities])) if capacities else float(target),
		"materials": rows,
	}


def build_period_targets(shift_rows, annual_target_qty):
	groups = {
		"Monthly": defaultdict(lambda: {"target": 0.0, "planned": 0.0}),
		"Weekly": defaultdict(lambda: {"target": 0.0, "planned": 0.0}),
		"Daily": defaultdict(lambda: {"target": 0.0, "planned": 0.0}),
	}
	target_rows = []
	planned_total = 0.0

	for row in shift_rows:
		shift_date = row["shift_date"]
		if not isinstance(shift_date, date):
			shift_date = date.fromisoformat(str(shift_date))
		quantity = float(row.get("planned_qty") or 0)
		target = float(row.get("target_qty") or quantity)
		planned_total += quantity
		month_key = shift_date.strftime("%Y-%m")
		iso_year, iso_week, _ = shift_date.isocalendar()
		week_key = f"{iso_year}-W{iso_week:02d}"
		day_key = shift_date.isoformat()
		for period_type, key in (
			("Monthly", month_key),
			("Weekly", week_key),
			("Daily", day_key),
		):
			groups[period_type][key]["target"] += target
			groups[period_type][key]["planned"] += quantity
		target_rows.append(
			{
				"period_type": "Shift",
				"period_label": f"{day_key} {row.get('shift_name', '')}".strip(),
				"period_start": shift_date,
				"period_end": shift_date,
				"planned_qty": quantity,
				"target_qty": target,
			}
		)

	target_rows.insert(
		0,
		{
			"period_type": "Annual",
			"period_label": "Total requested",
			"period_start": min((row["period_start"] for row in shift_rows), default=None),
			"period_end": max((row["period_end"] for row in shift_rows), default=None),
			"planned_qty": planned_total,
			"target_qty": float(annual_target_qty),
		},
	)

	for period_type in ("Monthly", "Weekly", "Daily"):
		for key, quantities in sorted(groups[period_type].items()):
			if period_type == "Monthly":
				year, month = (int(value) for value in key.split("-"))
				period_start = date(year, month, 1)
				next_month = date(year + (month == 12), month % 12 + 1, 1)
				period_end = next_month - timedelta(days=1)
			elif period_type == "Weekly":
				year, week = key.split("-W")
				period_start = date.fromisocalendar(int(year), int(week), 1)
				period_end = period_start + timedelta(days=6)
			else:
				period_start = date.fromisoformat(key)
				period_end = period_start

			target_rows.append(
				{
					"period_type": period_type,
					"period_label": key,
					"period_start": period_start,
					"period_end": period_end,
					"planned_qty": quantities["planned"],
					"target_qty": quantities["target"],
				}
			)

	return target_rows
