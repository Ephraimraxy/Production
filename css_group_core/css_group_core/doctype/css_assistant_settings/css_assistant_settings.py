import frappe
from frappe import _
from frappe.model.document import Document


class CSSAssistantSettings(Document):
	def validate(self):
		if int(self.hourly_limit or 0) < 1:
			frappe.throw(_("Allow at least one question per hour."))
		if self.use_ai and not (self.get_password("anthropic_api_key", raise_exception=False) or ""):
			frappe.throw(_("Add the API key before switching on AI mode, or untick Use AI."))
