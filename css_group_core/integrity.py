"""Integrity flags for a manufacturing run.

Flags are warnings for the reviewer. They never block saving and never edit
a figure; each carries a plain explanation so the owner can answer it.
"""
from datetime import datetime, timedelta


def evaluate_integrity_flags(
	*,
	good_qty,
	shift_date=None,
	shift_end=None,
	reported_at=None,
	actual_minutes=None,
	scheduled_minutes=None,
	downtime_minutes=None,
	ideal_rate_per_hour=None,
	previous_good_qty=None,
	round_base=50,
	late_grace_hours=12,
):
	flags = []

	def add(code, message):
		flags.append({"code": code, "message": message})

	good = float(good_qty or 0)
	if reported_at and shift_end:
		if reported_at < shift_end and shift_date and reported_at.date() < shift_date:
			add("FUTURE_DATED", "The run was reported before its shift date.")
		late = reported_at - shift_end
		if late > timedelta(hours=late_grace_hours):
			hours = round(late.total_seconds() / 3600, 1)
			add("LATE_ENTRY", f"Reported {hours} hours after the shift ended (allowed {late_grace_hours}).")
	elif reported_at and shift_date and reported_at.date() < shift_date:
		add("FUTURE_DATED", "The run was reported before its shift date.")
	if good > 0 and round_base and good % round_base == 0:
		add("ROUND_FIGURE", f"Good output {good:g} is an exact multiple of {round_base}; confirm it was counted.")
	if good > 0 and previous_good_qty is not None and abs(float(previous_good_qty) - good) < 1e-9:
		add("REPEATED_FIGURE", f"Good output {good:g} is identical to the previous run on this machine.")
	stopped = float(downtime_minutes or 0)
	running = float(actual_minutes) - stopped if actual_minutes else None
	if good > 0 and actual_minutes and running is not None and running <= 0:
		add("OUTPUT_WHILE_STOPPED", f"Good output {good:g} was recorded but the machine was stopped for the whole {actual_minutes:g} minutes.")
	elif actual_minutes and ideal_rate_per_hour and good > 0:
		ceiling = float(ideal_rate_per_hour) * running / 60 * 1.05
		if good > ceiling:
			add("OVER_CAPACITY", f"Good output {good:g} exceeds what the machine can make in {running:g} running minutes ({ceiling:g}).")
	if actual_minutes and scheduled_minutes and float(actual_minutes) > float(scheduled_minutes):
		add("HOURS_EXCEED", f"Actual time {actual_minutes:g} min is more than the {scheduled_minutes:g} min available.")
	return flags


def format_flags(flags):
	return "\n".join(f"[{f['code']}] {f['message']}" for f in flags)


def combine(date_value, time_value):
	return datetime.combine(date_value, time_value)
