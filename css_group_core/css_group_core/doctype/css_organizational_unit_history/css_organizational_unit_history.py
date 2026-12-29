import frappe
from frappe import _
from frappe.model.document import Document


class CSSOrganizationalUnitHistory(Document):
	"""One line per structural change to an organizational unit. Written by the system only; never edited or deleted."""

	def validate(self):
		if not self.flags.from_history_service:
			frappe.throw(_("Organization history is written by the system and cannot be added by hand."))
		if not self.is_new():
			frappe.throw(_("Organization history cannot be changed."))

	def on_trash(self):
		if not frappe.flags.in_test:
			frappe.throw(_("Organization history cannot be deleted."))
