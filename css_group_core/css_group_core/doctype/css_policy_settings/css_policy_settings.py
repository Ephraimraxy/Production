from frappe.model.document import Document

from css_group_core import policy


class CSSPolicySettings(Document):
	def validate(self):
		policy.validate_rows(self)
