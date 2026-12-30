import frappe
from frappe import _
from frappe.model.document import Document

from css_group_core.shift_readiness import CHECKS


class CSSShiftReadinessCheck(Document):
	def validate(self):
		if self.css_organizational_unit and self.company and frappe.db.get_value("CSS Organizational Unit", self.css_organizational_unit, "company") != self.company:
			frappe.throw(_("The unit does not belong to this company."))

	def before_submit(self):
		missing = [label for field, label in CHECKS if not self.get(field)]
		if missing:
			frappe.throw(_("Not everything is ready yet. Still to confirm: {0}. Tick each one when it is true, or leave the check unsubmitted and explain in the notes.").format("; ".join(missing)))
		clash = frappe.db.exists("CSS Shift Readiness Check", {"company": self.company, "workstation": self.workstation, "shift_date": self.shift_date,
			"shift_pattern": self.shift_pattern or "", "docstatus": 1, "name": ["!=", self.name]})
		if clash:
			frappe.throw(_("{0} already confirms this machine for this day and shift.").format(clash))
		self.confirmed_by = frappe.session.user
