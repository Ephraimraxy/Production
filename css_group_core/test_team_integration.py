import frappe
from frappe.tests.utils import FrappeTestCase


class TestIntegrationFixes(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_energy_reading_refuses_non_finite_numbers_with_a_plain_message(self):
		for bad in (float("inf"), float("nan")):
			doc = frappe.get_doc({"doctype": "CSS Energy Reading", "company": "CSS Group",
				"reading_date": "2026-12-01", "grid_kwh": bad})
			with self.assertRaises(frappe.ValidationError):
				doc.validate()

	def test_downtime_reason_needs_a_chosen_category(self):
		doc = frappe.get_doc({"doctype": "CSS Downtime Reason", "reason_name": "Team test reason no category"})
		with self.assertRaises(frappe.ValidationError):
			doc.insert()
		options = frappe.get_meta("CSS Downtime Reason").get_field("category").options.split("\n")
		self.assertEqual(options[0], "")
		self.assertIn("Power", options)
