import frappe
from frappe import _
from frappe.model.document import Document

from css_group_core.kpi_definitions import KEYS


class CSSKPIDefinition(Document):
	def validate(self):
		if self.kpi_key not in KEYS:
			frappe.throw(_("The dashboard can only calculate these figures: {0}.").format(", ".join(KEYS)))
		if not (self.label or "").strip() or not (self.description or "").strip():
			frappe.throw(_("Give each figure a name and a definition in plain words."))
