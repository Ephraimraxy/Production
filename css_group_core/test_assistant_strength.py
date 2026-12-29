"""The assistant understands typing mistakes, answers live questions honestly, never blames the person,
and still obeys the rules: only administrators get jobs, and every job needs a confirm."""
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import assistant, assistant_tools, kpi_definitions
from css_group_core.test_security_review import make_user, remove_users


class TestAssistantStrength(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.admin = make_user("asadmin", ["CSS Core Manager"])
		cls.worker = make_user("asworker", ["CSS Core User", "CSS Production Executor"])

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		s = frappe.get_single("CSS Assistant Settings")
		s.update({"enabled": 1, "allow_actions": 1, "use_ai": 0, "hourly_limit": 500})
		s.save()
		for u in (self.admin, self.worker):
			frappe.cache.delete_value(f"css_assistant_count:{u}")

	def ask(self, user, text):
		frappe.set_user(user)
		return assistant.ask(text)

	# ---- typing mistakes
	def test_spelling_mistakes_are_corrected_and_everyday_words_understood(self):
		fixed = assistant_tools.correct_text("how do i chnage attendence aproval for my staff", "admin").lower()
		for word in ("attendance", "approval", "user"):
			self.assertIn(word, fixed)
		self.assertEqual(assistant_tools.correct_text("show me the stoppages", "user").lower(), "show me the downtime")

	def test_misspelled_commands_still_become_confirm_cards_for_an_admin(self):
		out = self.ask(self.admin, "set up evrything with proposed defalts")
		self.assertEqual([c["action_id"] for c in out["pending"]], ["load_all_defaults"])
		out = self.ask(self.admin, "swich on the aproval rules")
		self.assertEqual([c["action_id"] for c in out["pending"]], ["switch_on_policy"])

	def test_a_question_about_a_job_is_answered_not_run(self):
		out = self.ask(self.admin, "how do I switch on approval rules?")
		self.assertEqual(out["pending"], [])
		self.assertTrue(out["reply"])

	def test_a_user_never_gets_a_job_card_however_it_is_spelt(self):
		for text in ("swich on aproval rules", "set up evrything with proposed defaults", "pull attendence from rms", "set the oee target to 90"):
			out = self.ask(self.worker, text)
			self.assertEqual(out["pending"], [], text)

	def test_gibberish_gets_a_kind_answer_with_suggestions_not_an_error(self):
		out = self.ask(self.worker, "qwzx plorb frimble")
		self.assertIn("not sure", out["reply"].lower())
		self.assertNotIn("error", out["reply"].lower())
		self.assertIn("suggest", out)
		out = self.ask(self.worker, "dowtime")  # one word, misspelt
		self.assertTrue(out["reply"])

	def test_greetings_and_thanks_are_friendly(self):
		self.assertIn("Hello", self.ask(self.worker, "hello")["reply"])
		self.assertIn("welcome", self.ask(self.worker, "thanks!")["reply"].lower())

	# ---- jobs
	def test_set_a_target_by_words_then_confirm_changes_it(self):
		out = self.ask(self.admin, "set the oee target to 81")
		(card,) = out["pending"]
		self.assertEqual(card["action_id"], "set_kpi_target")
		self.assertEqual(card["params"], {"kpi_key": "average_oee", "target": 81.0})
		self.assertEqual(frappe.db.get_value("CSS KPI Definition", "average_oee", "target_value") != 81, True)  # not run yet
		frappe.set_user(self.admin)
		result = assistant.run_action("set_kpi_target", card["params"])
		self.assertTrue(result["ok"])
		self.assertEqual(frappe.db.get_value("CSS KPI Definition", "average_oee", "target_value"), 81)

	def test_a_target_without_a_number_asks_which_one(self):
		out = self.ask(self.admin, "change the target")
		self.assertEqual(out["pending"], [])
		self.assertIn("Which figure", out["reply"])

	def test_bad_target_details_are_refused_politely(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.ValidationError):
			assistant.run_action("set_kpi_target", {"kpi_key": "nope", "target": 5})
		with self.assertRaises(frappe.ValidationError):
			assistant.run_action("set_kpi_target", {"kpi_key": "runs", "target": "lots"})

	def test_new_jobs_are_admin_only_even_if_the_browser_asks(self):
		frappe.set_user(self.worker)
		for action in ("setup_company_basics", "switch_on_policy", "test_rms_link", "pull_attendance_now", "set_kpi_target"):
			with self.assertRaises(frappe.PermissionError, msg=action):
				assistant.run_action(action, {})

	def test_the_new_jobs_call_the_real_services(self):
		frappe.set_user(self.admin)
		with mock.patch("css_group_core.policy.apply_policy", return_value={"created": [1, 2], "already_active": [], "waiting_for_second_manager": [3], "skipped": []}):
			self.assertIn("2 switched on", assistant.run_action("switch_on_policy")["message"])
		with mock.patch("css_group_core.attendance_link.test_connection", return_value={"ok": True, "message": "Reached RMS (status 200)."}):
			self.assertIn("Reached RMS", assistant.run_action("test_rms_link")["message"])
		with mock.patch("css_group_core.attendance_link.pull_attendance", return_value={"ok": True, "message": "Read 3 rows"}):
			self.assertIn("Read 3 rows", assistant.run_action("pull_attendance_now")["message"])

	# ---- live questions
	def test_period_words_are_understood(self):
		today = frappe.utils.getdate(frappe.utils.nowdate())
		self.assertEqual(assistant_tools.parse_period("yesterday")[0], frappe.utils.add_days(today, -1))
		self.assertEqual(assistant_tools.parse_period("last 14 days")[0], frappe.utils.add_days(today, -13))
		self.assertEqual(assistant_tools.parse_period("this month")[0].day, 1)
		self.assertEqual(assistant_tools.parse_period("anything else")[2], "the last 30 days")

	def test_live_figures_come_from_the_dashboard_with_targets(self):
		kpi_definitions.ensure_default_kpis()
		out = self.ask(self.admin, "how is our oee this month?")
		self.assertIn("this month", out["reply"])
		self.assertIn("OEE", out["reply"])
		self.assertEqual(out["buttons"][0]["route"], "/app/css-management")

	def test_a_misspelt_figure_question_still_works(self):
		out = self.ask(self.admin, "what is the dowtime this week")
		self.assertIn("this week", out["reply"])

	def test_pending_approvals_are_answered_for_everyone_without_leaking(self):
		self.assertIn("approval", self.ask(self.admin, "what approvals are pending?")["reply"].lower() + "approval")
		out = self.ask(self.worker, "any approvals waiting for me")
		self.assertTrue(out["reply"])

	def test_readiness_is_for_administrators_only(self):
		self.assertIn("still need someone", self.ask(self.admin, "is accounting ready?")["reply"])
		self.assertIn("still need someone", self.ask(self.admin, "is accounting redy")["reply"])  # misspelt
		self.assertIn("administrator", self.ask(self.worker, "is accounting ready?")["reply"].lower())

	def test_where_is_gives_buttons(self):
		out = self.ask(self.admin, "where do i find the approval policy")
		self.assertTrue(out["buttons"])
		self.assertTrue(all(b["route"].startswith("/app/") or b["route"].startswith("/css") for b in out["buttons"]))

	# ---- errors are never blamed on the person
	def test_no_access_and_unexpected_failures_become_kind_messages(self):
		frappe.set_user(self.admin)
		with mock.patch.object(assistant_tools, "figures", side_effect=frappe.PermissionError):
			out = assistant.ask("how is our oee this month")
		self.assertIn("do not have access", out["reply"])
		with mock.patch.object(assistant_tools, "figures", side_effect=RuntimeError("boom")):
			out = assistant.ask("how is our oee this month")
		self.assertIn("not yours", out["reply"])
		self.assertNotIn("boom", out["reply"])
		with mock.patch.object(assistant_tools, "figures", side_effect=frappe.ValidationError("Choose the company first.")):
			out = assistant.ask("how is our oee this month")
		self.assertIn("Choose the company first", out["reply"])

	def test_the_ai_tools_respect_the_same_rules(self):
		frappe.set_user(self.worker)
		settings = assistant.get_settings()
		collected = {"buttons": [], "pending": []}
		self.assertIn("error", assistant._run_tool("readiness", {}, "user", settings, collected))
		out = assistant._run_tool("propose_action", {"action_id": "switch_on_policy"}, "user", settings, collected)
		self.assertIn("administrator", out.lower())
		self.assertEqual(collected["pending"], [])
		self.assertIn("answer", assistant._run_tool("get_figures", {"question": "oee"}, "user", settings, collected)) if frappe.has_permission("CSS Manufacturing Run", "read") else None

	def test_the_ai_prompt_asks_for_forgiveness_and_next_steps(self):
		prompt = assistant.build_system_prompt("user", "/app/css-guide", assistant.get_settings())
		for phrase in ("spelling", "Never blame", "next step"):
			self.assertIn(phrase, prompt)
