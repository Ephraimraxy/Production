import frappe
from frappe import _
from frappe.model.document import Document


class CSSFitnessCheck(Document):
	def validate(self):
		if self.fit_for_duty == "Fit With Adjustment" and not (self.adjustment or "").strip():
			frappe.throw(_("Describe the adjustment."))
