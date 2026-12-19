from frappe.model.document import Document

from css_group_core.quality import CSSQualityBatchDispositionMixin


class CSSQualityBatchDisposition(Document, CSSQualityBatchDispositionMixin):
	def validate(self):
		self.validate_quality_batch_disposition()

	def before_submit(self):
		self.before_submit_quality_batch_disposition()

	def before_cancel(self):
		self.before_cancel_quality_batch_disposition()

	def on_submit(self):
		self.db_set("status", "Approved")

	def on_cancel(self):
		self.db_set("status", "Cancelled")
