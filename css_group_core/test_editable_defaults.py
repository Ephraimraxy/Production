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

	def _link_on(self, token="tok123"):
		s = frappe.get_doc("CSS Attendance Settings")
		s.rms_link_enabled, s.rms_url, s.rms_token, s.rms_days_back = 1, "https://rms.example.com/some/page", token, 3
		s.attendance_source = "CSS-RMS Fingerprint"
		s.save()

	class Fake:
		def __init__(self, status=200, payload=None):
			self.status_code = status
			self._payload = payload if payload is not None else {"rows": []}
			self.content = b"x"

		def json(self):
			return self._payload

	def test_only_the_fixed_read_only_path_on_the_site_is_ever_called(self):
		self.assertEqual(attendance_link.endpoint_for("https://cssgrouprms.com/admin/login?x=1"), "https://cssgrouprms.com/api/integration/attendance")

	def test_the_window_always_ends_on_the_utc_date_even_just_after_local_midnight(self):
		from datetime import date

		self._link_on()
		seen = {}

		def fake_get(url, **kw):
			seen.update(kw["params"])
			return self.Fake(200, {"rows": []})

		# the site's own date has already moved on to the 31st, but in UTC it is still the 30th
		with patch.object(attendance_link, "utc_today", return_value=date(2030, 1, 30)), \
				patch.object(frappe.utils, "nowdate", return_value="2030-01-31"), \
				patch.object(attendance_link, "check_address"), patch("requests.get", side_effect=fake_get):
			attendance_link.pull_attendance(days_back=3)
		self.assertEqual((seen["from"], seen["to"]), ("2030-01-28", "2030-01-30"))

	def test_rows_are_mapped_like_the_feed_script_and_guesses_are_never_made(self):
		rows, skipped = attendance_link.map_rows([
			{"staffId": "101", "date": "2030-01-02", "hoursWorked": 7.5, "manualStatus": None},
			{"staffId": "102", "date": "2030-01-02", "hoursWorked": 8, "manualStatus": "P"},
			{"staffId": "103", "date": "2030-01-02", "hoursWorked": 0, "manualStatus": "A"},   # hand-marked absence
			{"staffId": "104", "date": "2030-01-02", "hoursWorked": None},                       # no clock reading
			{"staffId": "", "date": "2030-01-02", "hoursWorked": 5},
			{"staffId": "105", "date": "bad", "hoursWorked": 5},
			{"staffId": "106", "date": "2030-01-02", "hoursWorked": 30},                         # more than a day
			"not a row",
		])
		self.assertEqual(rows, [{"employee": "101", "date": "2030-01-02", "minutes_present": 450},
			{"employee": "102", "date": "2030-01-02", "minutes_present": 480}])
		self.assertEqual(skipped, {"no_hours": 1, "manual_override": 1, "invalid": 4})

	def test_the_test_button_sends_the_token_as_a_header_and_reports_without_showing_content(self):
		self._link_on()
		seen = {}

		def fake_get(url, **kw):
			seen.update(kw, url=url)
			return self.Fake(200, {"rows": [{"staffId": "SECRET-STAFF"}]})

		with patch.object(attendance_link, "check_address", return_value="rms.example.com"), patch("requests.get", side_effect=fake_get):
			out = attendance_link.test_connection()
		self.assertTrue(out["ok"])
		self.assertIn("returned 1 rows", out["message"])
		self.assertNotIn("SECRET-STAFF", out["message"])
		self.assertEqual(seen["headers"]["Authorization"], "Bearer tok123")
		self.assertFalse(seen["allow_redirects"])
		self.assertEqual(seen["url"], "https://rms.example.com/api/integration/attendance")

	def test_a_rejected_token_or_a_missing_feature_is_explained(self):
		self._link_on()
		with patch.object(attendance_link, "check_address"), patch("requests.get", return_value=self.Fake(401)):
			out = attendance_link.test_connection()
		self.assertFalse(out["ok"])
		self.assertIn("not accepted", out["message"])
		with patch.object(attendance_link, "check_address"), patch("requests.get", return_value=self.Fake(404)):
			self.assertIn("not installed on RMS yet", attendance_link.test_connection()["message"])

	def test_pull_stores_attendance_and_repeating_it_creates_no_duplicates(self):
		self._link_on()
		day = frappe.utils.nowdate()
		payload = {"rows": [{"staffId": "PULL-1", "date": day, "hoursWorked": 8}, {"staffId": "PULL-2", "date": day, "hoursWorked": 6.5},
			{"staffId": "PULL-3", "date": day, "hoursWorked": 0, "manualStatus": "L"}]}
		frappe.db.delete("CSS Attendance Record", {"employee_ref": ["like", "PULL-%"]})
		with patch.object(attendance_link, "check_address"), patch("requests.get", return_value=self.Fake(200, payload)):
			first = attendance_link.pull_attendance()
			second = attendance_link.pull_attendance()
		self.assertEqual((first["saved"], first["updated"]), (2, 0))
		self.assertEqual((second["saved"], second["updated"]), (0, 2))
		self.assertEqual(frappe.db.count("CSS Attendance Record", {"employee_ref": ["like", "PULL-%"]}), 2)
		self.assertEqual(frappe.db.get_value("CSS Attendance Record", {"employee_ref": "PULL-2"}, "minutes_present"), 390)
		self.assertIn("2 updated", frappe.db.get_single_value("CSS Attendance Settings", "rms_last_pull"))

	def test_a_bad_answer_stores_nothing(self):
		self._link_on()
		with patch.object(attendance_link, "check_address"), patch("requests.get", return_value=self.Fake(403)):
			out = attendance_link.pull_attendance()
		self.assertFalse(out["ok"])
		with patch.object(attendance_link, "check_address"), patch("requests.get", return_value=self.Fake(200, {"unexpected": 1})):
			with self.assertRaises(frappe.ValidationError):
				attendance_link.pull_attendance()

	def test_the_hourly_job_does_nothing_unless_switched_on_and_never_crashes(self):
		with patch("requests.get") as get:
			s = frappe.get_doc("CSS Attendance Settings")
			s.rms_link_enabled = 0
			s.save()
			attendance_link.pull_attendance_scheduled()
			get.assert_not_called()
			self._link_on()
			s = frappe.get_doc("CSS Attendance Settings")
			s.attendance_source = "Production App Records"  # the app's own records are chosen, so RMS is not needed
			s.save()
			attendance_link.pull_attendance_scheduled()
			get.assert_not_called()
		self._link_on()
		with patch.object(attendance_link, "check_address"), patch("requests.get", side_effect=RuntimeError("boom")):
			attendance_link.pull_attendance_scheduled()  # must swallow the error
		self.assertIn("Could not read from RMS", frappe.db.get_single_value("CSS Attendance Settings", "rms_last_pull"))

	def test_a_non_manager_cannot_run_the_test(self):
		frappe.set_user(make_user("rmsplain", ["CSS Production Planner"]))
		with self.assertRaises(frappe.PermissionError):
			attendance_link.test_connection()
		with self.assertRaises(frappe.PermissionError):
			attendance_link.pull_attendance()
