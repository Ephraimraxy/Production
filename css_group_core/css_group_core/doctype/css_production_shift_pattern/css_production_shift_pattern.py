import math
from datetime import time

import frappe
from frappe import _
from frappe.model.document import Document

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _time_minutes(value):
	if isinstance(value, time):
		return value.hour * 60 + value.minute + value.second / 60
	parts = str(value).split(":")
	if len(parts) < 2:
		raise ValueError("Shift times must use HH:MM or HH:MM:SS.")
	try:
		hours, minutes = int(parts[0]), int(parts[1])
		seconds = int(parts[2]) if len(parts) > 2 else 0
	except ValueError as error:
		raise ValueError("Shift times must use HH:MM or HH:MM:SS.") from error
	if not (0 <= hours <= 23 and 0 <= minutes <= 59 and 0 <= seconds <= 59):
		raise ValueError("Shift times must be valid clock times.")
	return hours * 60 + minutes + seconds / 60


def calculate_shift_hours(start_time, end_time, break_minutes=0):
	start = _time_minutes(start_time)
	end = _time_minutes(end_time)
	break_minutes = float(break_minutes or 0)
	if not math.isfinite(break_minutes) or break_minutes < 0:
		raise ValueError("Unpaid break minutes must be finite and non-negative.")
	if end <= start:
		end += 24 * 60
	duration = end - start - break_minutes
	if duration <= 0 or duration > 24 * 60:
		raise ValueError("A shift must have positive working hours and cannot exceed 24 hours.")
	return duration / 60


def get_shift_interval(start_time, end_time, shift_date):
	start = _time_minutes(start_time)
	end = _time_minutes(end_time)
	if end <= start:
		end += 24 * 60
	base = shift_date.toordinal() * 24 * 60
	return base + start, base + end


class CSSProductionShiftPattern(Document):
	def validate(self):
		self.validate_weekdays()
		self.calculate_duration()

	def validate_weekdays(self):
		if not any(self.get(day) for day in WEEKDAYS):
			frappe.throw(_("Select at least one operating day for this shift pattern."))
		if int(self.default_available_operators or 0) < 0:
			frappe.throw(_("Available operators cannot be negative."))

	def calculate_duration(self):
		try:
			self.shift_hours = calculate_shift_hours(
				self.start_time,
				self.end_time,
				self.break_minutes,
			)
		except (TypeError, ValueError) as error:
			frappe.throw(_(str(error)))
