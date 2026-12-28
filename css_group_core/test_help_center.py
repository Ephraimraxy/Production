"""Guided tour, written guide and assistant: who is an admin, what each role is told and may run."""
import json
from pathlib import Path
from unittest import mock

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import assistant, help_center
from css_group_core.test_security_review import make_user, remove_users

ROOT = Path(__file__).resolve().parent.parent


class TestHelpCenter(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.admin = make_user("hcadmin", ["CSS Core Manager"])
		cls.worker = make_user("hcworker", ["CSS Core User", "CSS Production Executor"])

	@classmethod
	def tearDownClass(cls):
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		settings = frappe.get_single("CSS Assistant Settings")
		settings.update({"enabled": 1, "allow_actions": 1, "use_ai": 0, "hourly_limit": 30})
		settings.save()
		frappe.cache.delete_value(f"css_assistant_count:{self.worker}")
		frappe.cache.delete_value(f"css_assistant_count:{self.admin}")

	# ---- who is an admin
	def test_admin_is_detected_from_roles_on_the_server(self):
		self.assertEqual(help_center.get_mode(self.admin), "admin")
		self.assertEqual(help_center.get_mode(self.worker), "user")
		self.assertEqual(help_center.get_mode("Administrator"), "admin")

	def test_guest_cannot_use_help(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			help_center.get_tour()

	def test_tour_and_topics_differ_by_role(self):
		frappe.set_user(self.worker)
		user_tour = help_center.get_tour()
		frappe.set_user(self.admin)
		admin_tour = help_center.get_tour()
		self.assertEqual(user_tour["mode"], "user")
		self.assertEqual(admin_tour["mode"], "admin")
		self.assertNotEqual([s["id"] for s in user_tour["steps"]], [s["id"] for s in admin_tour["steps"]])
		user_ids = {t["id"] for t in help_center.topics_for("user")}
		self.assertNotIn("starter-data", user_ids)
		self.assertIn("starter-data", {t["id"] for t in help_center.topics_for("admin")})

	def test_every_route_is_an_allowed_page(self):
		content = help_center.get_content()
		routes = [t["route"] for t in content["topics"]]
		routes += [s["route"] for mode in content["tour"].values() for s in mode if s["route"]]
		for route in routes:
			self.assertTrue(assistant._safe_route(route), route)
		self.assertIsNone(assistant._safe_route("https://evil.example/app"))
		self.assertIsNone(assistant._safe_route("/api/method/frappe.ping"))
		self.assertIsNone(assistant._safe_route("/app/../etc"))

	# ---- tour progress
	def test_tour_is_due_once_then_can_be_reset(self):
		frappe.set_user(self.worker)
		boot = frappe._dict()
		help_center.boot_session(boot)
		self.assertTrue(boot.css_help["tour_due"])
		help_center.mark_tour_seen()
		boot = frappe._dict()
		help_center.boot_session(boot)
		self.assertFalse(boot.css_help["tour_due"])
		help_center.reset_tour()
		boot = frappe._dict()
		help_center.boot_session(boot)
		self.assertTrue(boot.css_help["tour_due"])

	def test_only_admin_can_reset_someone_elses_tour(self):
		frappe.set_user(self.worker)
		with self.assertRaises(frappe.PermissionError):
			help_center.reset_tour(self.admin)
		frappe.set_user(self.admin)
		self.assertTrue(help_center.reset_tour(self.worker)["ok"])

	# ---- assistant: built-in answers
	def test_built_in_answer_finds_the_guide_and_offers_a_button(self):
		frappe.set_user(self.worker)
		result = assistant.ask("How do I record downtime from my phone?")
		self.assertEqual(result["source"], "guide")
		self.assertIn("Downtime", result["reply"])
		self.assertTrue(result["buttons"])

	def test_user_does_not_get_admin_topics(self):
		frappe.set_user(self.worker)
		result = assistant.ask("how do I add a new user and give access")
		self.assertNotIn("Adding people and giving them access", result["reply"])

	def test_admin_gets_admin_topics(self):
		frappe.set_user(self.admin)
		result = assistant.ask("how do I add a new user and give access")
		self.assertIn("Adding people", result["reply"])

	def test_admin_command_creates_a_card_but_does_not_run(self):
		frappe.set_user(self.admin)
		result = assistant.ask("please switch attendance to both sources")
		self.assertEqual(result["pending"][0]["action_id"], "set_attendance_source")
		self.assertEqual(result["pending"][0]["params"], {"source": assistant.BOTH})

	def test_user_asking_for_an_admin_job_is_refused(self):
		frappe.set_user(self.worker)
		result = assistant.ask("load the starter data")
		self.assertEqual(result["pending"], [])
		self.assertIn("administrator", result["reply"].lower())

	# ---- assistant: running jobs
	def test_run_action_blocks_a_non_admin_even_if_the_browser_asks(self):
		frappe.set_user(self.worker)
		with self.assertRaises(frappe.PermissionError):
			assistant.run_action("remove_starter_data")

	def test_run_action_needs_actions_switched_on(self):
		frappe.set_user("Administrator")
		settings = frappe.get_single("CSS Assistant Settings")
		settings.allow_actions = 0
		settings.save()
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.PermissionError):
			assistant.run_action("remove_starter_data")

	def test_unknown_action_is_refused(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.ValidationError):
			assistant.run_action("drop_all_tables")

	def test_admin_can_add_and_switch_a_downtime_reason(self):
		frappe.set_user(self.admin)
		category = "Power"
		out = assistant.run_action("add_downtime_reason", json.dumps({"reason_name": "Power: Test Surge", "category": category}))
		self.assertTrue(out["ok"])
		self.assertTrue(frappe.db.exists("CSS Downtime Reason", "Power: Test Surge"))
		assistant.run_action("set_downtime_reason_enabled", json.dumps({"reason_name": "Power: Test Surge", "enabled": 0}))
		self.assertEqual(frappe.db.get_value("CSS Downtime Reason", "Power: Test Surge", "is_enabled"), 0)

	def test_bad_action_details_are_rejected(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.ValidationError):
			assistant.run_action("set_attendance_source", json.dumps({"source": "Nonsense"}))

	# ---- limits and switches
	def test_rate_limit(self):
		frappe.set_user("Administrator")
		settings = frappe.get_single("CSS Assistant Settings")
		settings.hourly_limit = 2
		settings.save()
		frappe.set_user(self.worker)
		assistant.ask("downtime")
		assistant.ask("downtime")
		with self.assertRaises(frappe.ValidationError):
			assistant.ask("downtime")

	def test_assistant_can_be_switched_off(self):
		frappe.set_user("Administrator")
		settings = frappe.get_single("CSS Assistant Settings")
		settings.enabled = 0
		settings.save()
		frappe.set_user(self.worker)
		with self.assertRaises(frappe.PermissionError):
			assistant.ask("hello")

	def test_ai_cannot_be_enabled_without_a_key(self):
		settings = frappe.get_single("CSS Assistant Settings")
		settings.use_ai = 1
		with self.assertRaises(frappe.ValidationError):
			settings.save()

	# ---- assistant: AI path (network mocked)
	def _ai_settings(self):
		frappe.set_user("Administrator")
		settings = frappe.get_single("CSS Assistant Settings")
		settings.update({"use_ai": 1, "anthropic_api_key": "sk-test-not-real"})
		settings.save()

	def test_ai_path_uses_tools_and_cannot_run_admin_jobs_for_a_user(self):
		self._ai_settings()
		replies = [
			{"stop_reason": "tool_use", "content": [
				{"type": "tool_use", "id": "t1", "name": "propose_action", "input": {"action_id": "remove_starter_data"}},
				{"type": "tool_use", "id": "t2", "name": "navigate", "input": {"route": "https://evil.example", "label": "x"}},
			]},
			{"stop_reason": "end_turn", "content": [{"type": "text", "text": "Please ask your administrator."}]},
		]
		frappe.set_user(self.worker)
		with mock.patch.object(assistant, "_call_claude", side_effect=replies):
			result = assistant.ask("clear out the starter data")
		self.assertEqual(result["source"], "ai")
		self.assertEqual(result["pending"], [])
		self.assertEqual(result["buttons"], [])

	def test_ai_proposal_for_admin_becomes_a_confirm_card(self):
		self._ai_settings()
		replies = [
			{"stop_reason": "tool_use", "content": [
				{"type": "tool_use", "id": "t1", "name": "propose_action", "input": {"action_id": "load_starter_data"}}]},
			{"stop_reason": "end_turn", "content": [{"type": "text", "text": "Check the card and press Confirm."}]},
		]
		frappe.set_user(self.admin)
		with mock.patch.object(assistant, "_call_claude", side_effect=replies):
			result = assistant.ask("set me up with sample data")
		self.assertEqual(result["pending"][0]["action_id"], "load_starter_data")

	def test_ai_failure_falls_back_to_the_guide(self):
		self._ai_settings()
		frappe.set_user(self.worker)
		with mock.patch.object(assistant, "_call_claude", side_effect=RuntimeError("down")):
			result = assistant.ask("how do I record downtime")
		self.assertEqual(result["source"], "guide")

	def test_system_prompt_tells_the_model_who_is_asking(self):
		settings = frappe.get_single("CSS Assistant Settings")
		self.assertIn("ADMINISTRATOR", assistant.build_system_prompt("admin", "/app", settings))
		self.assertIn("ORDINARY USER", assistant.build_system_prompt("user", "/app", settings))

	# ---- act-as list
	def test_enrolled_user_list_is_admin_only(self):
		frappe.set_user(self.worker)
		with self.assertRaises(frappe.PermissionError):
			help_center.list_enrolled_users()
		frappe.set_user(self.admin)
		names = [u["name"] for u in help_center.list_enrolled_users()]
		self.assertIn(self.worker, names)
		self.assertNotIn(self.admin, names)
		self.assertNotIn("Administrator", names)

	def test_admin_login_page_only_lists_people_to_an_administrator(self):
		import importlib

		page = importlib.import_module("css_group_core.www.css_admin_login")
		frappe.set_user("Guest")
		ctx = frappe._dict()
		page.get_context(ctx)
		self.assertEqual((ctx.step, ctx.users), ("login", []))
		frappe.set_user(self.worker)
		ctx = frappe._dict()
		page.get_context(ctx)
		self.assertEqual((ctx.step, ctx.users), ("denied", []))
		frappe.set_user(self.admin)
		ctx = frappe._dict()
		page.get_context(ctx)
		self.assertEqual(ctx.step, "choose")
		self.assertIn(self.worker, [u["name"] for u in ctx.users])

	# ---- written guides
	def test_written_guides_match_the_content_file(self):
		for mode, name in (("admin", "ADMIN_GUIDE.md"), ("user", "USER_GUIDE.md")):
			path = ROOT / "docs" / name
			if not path.parent.exists():
				self.skipTest("the docs folder is not part of this copy of the app")
			self.assertTrue(path.exists(), f"{name} missing: run render_guides")
			self.assertEqual(path.read_text(encoding="utf-8"), help_center.render_guide_markdown(mode), name)
