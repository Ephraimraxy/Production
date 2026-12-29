import frappe
from frappe.model.document import Document

from css_group_core.attendance_source import SOURCES


class CSSAttendanceSettings(Document):
	def validate(self):
		if self.attendance_source not in SOURCES:
			frappe.throw("Choose a valid attendance source.")
		if (self.mismatch_tolerance_minutes or 0) < 0:
			frappe.throw("Mismatch tolerance cannot be negative.")
		from css_group_core.attendance_link import validate_settings

		validate_settings(self)
