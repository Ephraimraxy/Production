import frappe
from frappe import _
from frappe.model.document import Document


class CSSDowntimeReason(Document):
	def validate(self):
		self.reason_name = (self.reason_name or "").strip()
		if not self.reason_name:
			frappe.throw(_("Enter a reason name."))

	def on_trash(self):
		if frappe.db.exists("CSS Manufacturing Run Downtime", {"cause": self.name}):
			frappe.throw(
				_("This reason is used by recorded downtime. Disable it instead of deleting it.")
			)
