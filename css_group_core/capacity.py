def validate_capacity_ladder(nameplate, proven, realistic):
	"""Nameplate (maker's claim) >= proven (tested) >= realistic (day-to-day)."""
	values = {"Nameplate": nameplate, "Proven": proven, "Realistic": realistic}
	for label, value in values.items():
		if value is not None and float(value) < 0:
			raise ValueError(f"{label} rate cannot be negative.")
	if nameplate and proven and float(proven) > float(nameplate):
		raise ValueError("Proven rate cannot be higher than the nameplate rate.")
	if proven and realistic and float(realistic) > float(proven):
		raise ValueError("Realistic rate cannot be higher than the proven rate.")
	if nameplate and realistic and float(realistic) > float(nameplate):
		raise ValueError("Realistic rate cannot be higher than the nameplate rate.")


def utilisation(actual_output, hours_run, rate_per_hour):
	"""Percent of a stated capacity actually used."""
	if not rate_per_hour or not hours_run or float(rate_per_hour) <= 0 or float(hours_run) <= 0:
		return None
	return round(float(actual_output or 0) / (float(rate_per_hour) * float(hours_run)) * 100, 2)


def capacity_bridge(actual_output, hours_run, nameplate, proven, realistic, achievable_hours_per_day=None, scheduled_hours=None):
	out = {
		"vs_nameplate_percent": utilisation(actual_output, hours_run, nameplate),
		"vs_proven_percent": utilisation(actual_output, hours_run, proven),
		"vs_realistic_percent": utilisation(actual_output, hours_run, realistic),
		"hours_lost_to_power": None,
	}
	if achievable_hours_per_day is not None and scheduled_hours:
		out["hours_lost_to_power"] = max(float(scheduled_hours) - float(achievable_hours_per_day), 0.0)
	return out
