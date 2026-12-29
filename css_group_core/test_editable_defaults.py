"""Editable KPI definitions, approval policy and the CSS-RMS link settings."""
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

from css_group_core import attendance_link, kpi_definitions, policy
from css_group_core.test_security_review import make_user, remove_users


class TestKpiDefinitions(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.db.rollback()

	def test_defaults_exist_and_are_never_overwritten(self):
		kpi_definitions.ensure_default_kpis()
		self.assertEqual(set(frappe.get_all("CSS KPI Definition", pluck="name")), set(kpi_definitions.KEYS))
		frappe.db.set_value("CSS KPI Definition", "average_oee", {"label": "Line efficiency", "target_value": 80})
		self.assertEqual(kpi_definitions.ensure_default_kpis(), 0)
		d = kpi_definitions.get_definitions()["average_oee"]
		self.assertEqual((d["label"], d["target_value"]), ("Line efficiency", 80))

	def test_an_edit_reaches_the_dashboard_and_a_switched_off_figure_disappears(self):
		from css_group_core.management_dashboard import get_dashboard

		if not frappe.db.exists("Company", "CSS Group"):
			self.skipTest("needs the CSS Group company")
		kpi_definitions.ensure_default_kpis()
		frappe.db.set_value("CSS KPI Definition", "flagged_runs", {"label": "Runs needing a look", "is_enabled": 0})
		frappe.db.set_value("CSS KPI Definition", "runs", {"label": "Batches run", "description": "Our own words."})
		tiles = {t["key"]: t for t in get_dashboard("CSS Group", "2030-01-01", "2030-01-31")["tiles"]}
		self.assertNotIn("flagged_runs", tiles)
		self.assertEqual((tiles["runs"]["label"], tiles["runs"]["description"]), ("Batches run", "Our own words."))

	def test_target_status_follows_the_direction(self):
		self.assertEqual(kpi_definitions.target_status(80, 75, False), "met")
		self.assertEqual(kpi_definitions.target_status(70, 75, False), "missed")
		self.assertEqual(kpi_definitions.target_status(1, 0, True), "missed")
		self.assertIsNone(kpi_definitions.target_status(None, 75, False))
		self.assertIsNone(kpi_definitions.target_status(5, None, False))

	def test_only_known_figures_can_be_defined(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "CSS KPI Definition", "kpi_key": "made_up", "label": "x", "description": "y"}).insert(ignore_permissions=True)


class TestApprovalPolicy(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		if not self.company:
			self.skipTest("needs the CSS Group company")
		frappe.db.delete("CSS Approval Workflow Rule")
		s = frappe.get_doc("CSS Policy Settings")
		s.rows = []
		s.company = self.company
		s.save()

	def test_default_policy_is_filled_once_and_every_row_is_valid(self):
		self.assertGreaterEqual(policy.ensure_default_policy(), 8)
		self.assertEqual(policy.ensure_default_policy(), 0)  # an existing table is left alone
		s = frappe.get_doc("CSS Policy Settings")
		self.assertEqual({r.reference_doctype for r in s.rows}, set(__import__("css_group_core.approvals", fromlist=["x"]).APPROVAL_DOCTYPES))
		for r in s.rows:
			self.assertTrue(frappe.db.exists("Role", r.approval_role), r.approval_role)

	def test_switching_on_creates_real_rules_and_a_second_call_changes_nothing(self):
		policy.ensure_default_policy()
		first = policy.apply_policy()
		self.assertEqual(len(first["created"]), 8)
		self.assertEqual(frappe.db.count("CSS Approval Workflow Rule", {"docstatus": 1}), 8)
		again = policy.apply_policy()
		self.assertEqual((again["created"], len(again["already_active"])), ([], 8))

	def test_unticked_rows_are_not_switched_on_and_edits_are_validated(self):
		policy.ensure_default_policy()
		s = frappe.get_doc("CSS Policy Settings")
		for r in s.rows:
			r.is_enabled = 1 if r.reference_doctype == "CSS Production Plan" else 0
		s.save()
		out = policy.apply_policy()
		self.assertEqual(out["created"], ["CSS Production Plan"])
		s.rows[0].escalation_after_hours = 0  # hours without a role (or the reverse) is refused
		with self.assertRaises(frappe.ValidationError):
			s.save()

	def test_a_manager_who_made_the_rule_cannot_also_activate_it(self):
		policy.ensure_default_policy()
		manager = make_user("polmgr", ["CSS Core Manager"])
		frappe.set_user(manager)
		out = policy.apply_policy()
		self.assertEqual(out["created"], [])
		self.assertEqual(len(out["waiting_for_second_manager"]), 8)
		self.assertEqual(frappe.db.count("CSS Approval Workflow Rule", {"docstatus": 0}), 8)

	def test_a_user_without_the_manager_role_is_refused(self):
		frappe.set_user(make_user("polplain", ["CSS Production Planner"]))
		with self.assertRaises(frappe.PermissionError):
			policy.apply_policy()
		with self.assertRaises(frappe.PermissionError):
			policy.get_policy_status()


class TestRmsLink(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.db.rollback()

	def test_addresses_are_checked(self):
		for bad in ("http://rms.example.com", "ftp://x.example.com", "https://user:pw@rms.example.com", "", "https://"):
			with self.assertRaises(frappe.ValidationError, msg=bad):
				attendance_link.check_address(bad)
		for private in ("https://127.0.0.1", "https://localhost", "https://10.0.0.5", "https://192.168.1.10", "https://169.254.169.254"):
			with self.assertRaises(frappe.ValidationError, msg=private):
				attendance_link.check_address(private)

	def test_settings_refuse_a_bad_address_only_when_the_link_is_on(self):
		s = frappe.get_doc("CSS Attendance Settings")
		s.rms_link_enabled = 0
		s.rms_url = "http://rms.example.com"
		s.save()  # switched off, so it is just a note
		s.rms_link_enabled = 1
		with self.assertRaises(frappe.ValidationError):
			s.save()
		s = frappe.get_doc("CSS Attendance Settings")
		s.rms_link_enabled, s.rms_url, s.rms_token = 1, "https://rms.example.com", "secret-token"
		s.save()
		self.assertEqual(frappe.get_doc("CSS Attendance Settings").get_password("rms_token"), "secret-token")

	def test_the_test_button_reports_status_but_never_content_and_sends_the_token_as_a_header(self):
		s = frappe.get_doc("CSS Attendance Settings")
		s.rms_link_enabled, s.rms_url, s.rms_token = 1, "https://rms.example.com/api", "tok123"
		s.save()
		seen = {}

		class Fake:
			status_code = 200
			text = "SECRET BODY"

		def fake_get(url, **kw):
			seen.update(kw)
			return Fake()

		with patch.object(attendance_link, "check_address", return_value="rms.example.com"), patch("requests.get", side_effect=fake_get):
			out = attendance_link.test_connection()
		self.assertTrue(out["ok"])
		self.assertNotIn("SECRET BODY", out["message"])
		self.assertEqual(seen["headers"]["Authorization"], "Bearer tok123")
		self.assertFalse(seen["allow_redirects"])
		self.assertIn("status 200", frappe.db.get_single_value("CSS Attendance Settings", "rms_last_test"))

	def test_a_non_manager_cannot_run_the_test(self):
		frappe.set_user(make_user("rmsplain", ["CSS Production Planner"]))
		with self.assertRaises(frappe.PermissionError):
			attendance_link.test_connection()
