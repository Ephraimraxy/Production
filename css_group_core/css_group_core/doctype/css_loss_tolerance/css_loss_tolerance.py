import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from css_group_core.tolerance import validate_tolerance_values


class CSSLossTolerance(Document):
	def validate(self):
		try:
			validate_tolerance_values(self.tolerance_percent, self.valid_from, self.valid_to)
		except ValueError as error:
			frappe.throw(_(str(error)))
		self.validate_scope()
		self.validate_no_overlap()

	def validate_scope(self):
		if self.css_organizational_unit:
			unit = frappe.db.get_value(
				"CSS Organizational Unit",
				self.css_organizational_unit,
				["company", "is_active"],
				as_dict=True,
			)
			if not unit:
				frappe.throw(_("Organizational Unit {0} was not found.").format(self.css_organizational_unit))
			if unit.company != self.company:
				frappe.throw(_("The Organizational Unit must belong to the selected Company."))

	def validate_no_overlap(self):
		if not self.is_active:
			return
		rows = frappe.get_all(
			"CSS Loss Tolerance",
			filters={
				"company": self.company,
				"docstatus": 1,
				"is_active": 1,
				"name": ["!=", self.name or ""],
				"css_organizational_unit": self.css_organizational_unit or ["is", "not set"],
				"item_code": self.item_code or ["is", "not set"],
			},
			fields=["name", "valid_from", "valid_to"],
		)
		start, end = getdate(self.valid_from), getdate(self.valid_to)
		for row in rows:
			if getdate(row.valid_from) <= end and start <= getdate(row.valid_to):
				frappe.throw(
					_("An active tolerance {0} already covers part of this scope and date range.").format(
						row.name
					)
				)
