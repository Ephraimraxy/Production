"""The printed forms: they exist after install, and they render real records with the figures a reader needs."""
import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import starter_setup as s

COMPANY = "CSS Group"
FORMATS = {
	"CSS Production Plan Sheet": "CSS Production Plan",
	"CSS Manufacturing Run Sheet": "CSS Manufacturing Run",
	"CSS Reconciliation Report": "CSS Production Reconciliation",
}


class TestPrintFormats(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDownClass()

	def test_formats_are_installed_for_the_right_documents(self):
		for name, doctype in FORMATS.items():
			self.assertEqual(frappe.db.get_value("Print Format", name, "doc_type"), doctype, name)
			self.assertEqual(frappe.db.get_value("Print Format", name, "standard"), "Yes")

	def test_plan_and_run_sheets_render_a_real_practice_record(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			self.skipTest("needs the CSS Group company")
		s.load_starter_data(COMPANY, commit=False)
		s.load_demo_run(COMPANY, commit=False)

		run = frappe.get_doc("CSS Manufacturing Run", {"run_code": "STARTER-RUN-FPP-001"})
		html = frappe.get_print("CSS Manufacturing Run", run.name, print_format="CSS Manufacturing Run Sheet")
		for text in ("Manufacturing Run", run.name, "STARTER-RUN-FPP-001", "Sign-off", "DRAFT - NOT FINAL"):
			self.assertIn(text, html)

		plan = frappe.get_doc("CSS Production Plan", run.production_plan)
		html = frappe.get_print("CSS Production Plan", plan.name, print_format="CSS Production Plan Sheet")
		for text in ("Production Plan", plan.plan_code, "Material requirements", "Configuration fingerprint", "Approved by"):
			self.assertIn(text, html)
		self.assertNotIn("Traceback", html)
		# a plan has hundreds of daily and shift targets; the printed sheet must stay a few pages, not a book
		self.assertLess(html.count("<tr"), 60)
		self.assertIn("not printed here", html)

	def test_reconciliation_report_renders_with_the_tolerance_warning(self):
		frappe.set_user("Administrator")
		html_source = frappe.db.get_value("Print Format", "CSS Reconciliation Report", "html")
		# render the template against a stand-in document, so this works even when no reconciliation exists yet
		doc = frappe.new_doc("CSS Production Reconciliation")
		doc.company = COMPANY
		doc.name = "REC-TEST"
		doc.unexplained_output_percent = 5
		doc.applied_tolerance_percent = 2
		out = frappe.render_template(html_source, {"doc": doc, "frappe": frappe})
		self.assertIn("LOSS ABOVE TOLERANCE", out)
		doc.unexplained_output_percent = 1
		self.assertNotIn("LOSS ABOVE TOLERANCE", frappe.render_template(html_source, {"doc": doc, "frappe": frappe}))
