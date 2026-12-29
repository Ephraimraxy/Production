import frappe
from frappe import _
from frappe.model.document import Document


class CSSRuleHistory(Document):
	"""One line each time a machine rate, loss tolerance or quality specification comes into force or is withdrawn.
	Written by the system only; never edited or deleted."""

	def validate(self):
		if not self.flags.from_history_service:
			frappe.throw(_("Rate and limit history is written by the system and cannot be added by hand."))
		if not self.is_new():
			frappe.throw(_("Rate and limit history cannot be changed."))

	def on_trash(self):
		if not frappe.flags.in_test:
			frappe.throw(_("Rate and limit history cannot be deleted."))
