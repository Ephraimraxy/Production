from frappe.model.document import Document

from css_group_core.release_readiness import apply_checks


class CSSReleaseReadiness(Document):
	def validate(self):
		apply_checks(self)
