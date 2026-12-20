"""Hours-based maintenance due dates (hours by default)."""


def next_due_hours(meter_last, meter_interval):
	if meter_interval is None or float(meter_interval) <= 0:
		raise ValueError("Service interval in hours must be greater than zero.")
	if meter_last is None or float(meter_last) < 0:
		raise ValueError("Last service reading cannot be negative.")
	return float(meter_last) + float(meter_interval)


def hours_status(meter_current, meter_last, meter_interval, warn_fraction=0.1):
	"""Return remaining hours and a status: OK, Due Soon, Overdue."""
	due = next_due_hours(meter_last, meter_interval)
	if meter_current is None or float(meter_current) < float(meter_last):
		raise ValueError("Current reading cannot be below the last service reading.")
	remaining = due - float(meter_current)
	if remaining < 0:
		status = "Overdue"
	elif remaining <= float(meter_interval) * warn_fraction:
		status = "Due Soon"
	else:
		status = "OK"
	return {"next_due_hours": due, "hours_remaining": remaining, "status": status}


def hours_to_days(hours, running_hours_per_day):
	"""Convert remaining machine hours into working days ahead."""
	if not running_hours_per_day or float(running_hours_per_day) <= 0:
		return None
	return max(float(hours), 0.0) / float(running_hours_per_day)


def run_hours(minutes_list):
	return round(sum(float(m or 0) for m in minutes_list) / 60, 2)
