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


class TestReviewerFixes(FrappeTestCase):
	def test_overdue_count_includes_service_date_overdue(self):
		from css_group_core import reports_kpi
		events = [
			{"hours_status": "Overdue", "status": "Open"},
			{"hours_status": None, "next_service_date": "2026-11-01", "status": "Open"},
			{"hours_status": None, "next_service_date": "2027-02-01", "status": "Open"},
			{"hours_status": "Overdue", "status": "Completed"},
		]
		self.assertEqual(reports_kpi.count_overdue_events(events), 1)
		self.assertEqual(reports_kpi.count_overdue_events(events, today="2026-12-20"), 2)

	def test_downtime_chart_does_not_include_the_total_row(self):
		import inspect

		from css_group_core.css_group_core.report.css_downtime_analysis import css_downtime_analysis
		source = inspect.getsource(css_downtime_analysis.execute)
		self.assertLess(source.index("downtime_chart(rows)"), source.index('_("Total")'))

	def test_only_the_named_approver_can_submit(self):
		from css_group_core.permissions import validate_independent_approval
		doc = frappe._dict(approved_by="c@example.com", owner="a@example.com")
		original = frappe.session.user
		try:
			frappe.session.user = "b@example.com"
			with self.assertRaises(frappe.ValidationError):
				validate_independent_approval(doc)
			frappe.session.user = "c@example.com"
			validate_independent_approval(doc)
			frappe.session.user = "a@example.com"
			with self.assertRaises(frappe.ValidationError):
				validate_independent_approval(doc)
		finally:
			frappe.session.user = original

	def test_entry_js_rereads_the_queue_after_a_slow_send(self):
		from pathlib import Path
		js = (Path(__file__).parent / "public/js/entry.js").read_text()
		start = js.index("function sync()")
		body = js[start:js.index("addEventListener", start)]
		self.assertIn("queue().filter", body)       # filters the live queue, not the snapshot
		self.assertNotIn("q.filter", body)
		self.assertIn("syncing", body)              # no overlapping sends
