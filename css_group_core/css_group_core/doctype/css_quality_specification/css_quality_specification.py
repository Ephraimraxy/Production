import frappe
from frappe.model.document import Document

from css_group_core.quality import CSSQualitySpecificationMixin


class CSSQualitySpecification(Document, CSSQualitySpecificationMixin):
	def validate(self):
		self.validate_quality_specification()

	def before_submit(self):
		self.before_submit_quality_specification()

	def before_cancel(self):
		self.before_cancel_quality_specification()

	def on_submit(self):
		self.on_submit_quality_specification()

	def on_cancel(self):
		self.on_cancel_quality_specification()
