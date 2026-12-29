"""Rate and limit history: each approval and withdrawal is recorded, cannot be altered, and the past can be shown."""
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, get_datetime, nowdate

from css_group_core import rule_history
from css_group_core.starter_setup import _evidence_file

COMPANY = "CSS Group"
TOL = "CSS Loss Tolerance"


class TestRuleHistory(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			self.skipTest("needs the CSS Group company")
		frappe.db.delete("CSS Approval Workflow Rule")
		frappe.db.delete("CSS Rule History")

	def _tolerance(self, percent, year, **extra):
		doc = frappe.get_doc({"doctype": TOL, "company": COMPANY, "tolerance_percent": percent, "valid_from": f"{year}-01-01",
			"valid_to": f"{year}-12-31", "is_active": 1, "approved_by": "Administrator",
			"source_evidence": _evidence_file(), **extra})
		doc.insert()
		return doc

	def _lines(self, name):
		return frappe.get_all("CSS Rule History", filters={"source_name": name}, fields=["*"], order_by="creation asc, name asc")

	def test_submit_and_cancel_are_recorded_with_the_figures(self):
		doc = self._tolerance(3, 2051)
		self.assertEqual(self._lines(doc.name), [])  # a draft is not in force
		doc.submit()
		(line,) = self._lines(doc.name)
		self.assertEqual((line.event, line.rule_type), ("In force", "Loss tolerance"))
		self.assertIn("Tolerance %: 3", line.figures)
		self.assertTrue(rule_history.verify_line(line))
		doc.reload()
		doc.cancel()
		self.assertEqual([x.event for x in self._lines(doc.name)], ["In force", "Withdrawn"])

	def test_the_past_can_be_shown_after_a_change_by_cancel_and_amend(self):
		old = self._tolerance(3, 2052)
		old.submit()
		frappe.db.set_value("CSS Rule History", {"source_name": old.name}, "changed_on", get_datetime("2052-01-05 09:00:00"))
		old.reload()
		old.cancel()
		frappe.db.set_value("CSS Rule History", {"source_name": old.name, "event": "Withdrawn"}, "changed_on", get_datetime("2052-06-01 09:00:00"))
		new = self._tolerance(5, 2052)
		new.submit()
		frappe.db.set_value("CSS Rule History", {"source_name": new.name}, "changed_on", get_datetime("2052-06-01 09:05:00"))
		before = [r for r in rule_history.rules_as_of("2052-03-01", COMPANY) if r["source_doctype"] == TOL]
		after = [r for r in rule_history.rules_as_of("2052-07-01", COMPANY) if r["source_doctype"] == TOL]
		self.assertEqual([r["source_name"] for r in before], [old.name])
		self.assertIn("Tolerance %: 3", before[0]["figures"])
		self.assertEqual([r["source_name"] for r in after], [new.name])
		self.assertIn("Tolerance %: 5", after[0]["figures"])
		self.assertEqual(rule_history.rules_as_of("2051-12-31", COMPANY, TOL), [])  # before anything was recorded

	def test_a_date_outside_the_validity_window_shows_nothing(self):
		doc = self._tolerance(4, 2053)
		doc.submit()
		frappe.db.set_value("CSS Rule History", {"source_name": doc.name}, "changed_on", get_datetime("2053-01-01 00:10:00"))
		self.assertEqual(len(rule_history.rules_as_of("2053-06-01", COMPANY, TOL)), 1)
		self.assertEqual(rule_history.rules_as_of("2054-01-02", COMPANY, TOL), [])

	def test_lines_cannot_be_added_changed_or_tampered_with_unseen(self):
		doc = self._tolerance(3, 2054)
		doc.submit()
		(line,) = self._lines(doc.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "CSS Rule History", "source_doctype": TOL, "source_name": "X", "event": "In force", "rule_type": "x"}).insert()
		row = frappe.get_doc("CSS Rule History", line.name)
		row.figures = "Tolerance %: 99"
		with self.assertRaises(frappe.ValidationError):
			row.save()
		frappe.db.set_value("CSS Rule History", line.name, "figures", "Tolerance %: 99")  # altered straight in the database
		tampered = frappe.get_all("CSS Rule History", filters={"name": line.name}, fields=["*"])[0]
		self.assertFalse(rule_history.verify_line(tampered))

	def test_baseline_covers_records_in_force_before_history_and_is_repeatable(self):
		doc = self._tolerance(3, 2055)
		doc.submit()
		frappe.db.delete("CSS Rule History", {"source_name": doc.name})  # as if it was approved before history existed
		made = rule_history.ensure_baseline()
		self.assertGreaterEqual(made, 1)
		self.assertEqual([x.event for x in self._lines(doc.name)], ["Baseline"])
		self.assertEqual(rule_history.ensure_baseline(), 0)

	def test_only_managers_can_read_the_report(self):
		from css_group_core.css_group_core.report.css_rules_as_of.css_rules_as_of import execute
		from css_group_core.test_security_review import make_user, remove_users

		frappe.set_user(make_user("rulehist", ["CSS Production Planner"]))
		try:
			with self.assertRaises(frappe.PermissionError):
				execute({"as_of": nowdate()})
		finally:
			frappe.set_user("Administrator")
			remove_users()
		columns, rows, message = execute({"as_of": add_days(nowdate(), 1)})
		self.assertTrue(columns)
