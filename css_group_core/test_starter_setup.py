"""The starter pack: loads once, never overwrites Admin's edits, removes only what nothing uses."""
import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import starter_setup as s

COMPANY = "CSS Group"


def _clean_up_starter_data():
	"""Leave the site as found: other tests assume there is no starter data."""
	frappe.set_user("Administrator")
	frappe.db.rollback()


class TestStarterSetup(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		_clean_up_starter_data()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			self.skipTest("needs the CSS Group company")
		s.load_starter_data(COMPANY, commit=False)

	def test_load_is_repeatable_and_creates_every_kind_of_placeholder(self):
		again = s.load_starter_data(COMPANY, commit=False)
		self.assertEqual(again["created"], 0)
		kinds = {r["what"] for r in again["results"]}
		for expected in ("Unit", "Warehouse", "Item", "Recipe (BOM)", "Machine rate", "Loss tolerance",
				"Quality specification", "Shift", "Safety checklist", "Downtime reasons", "Approvers"):
			self.assertIn(expected, kinds)

	def test_admin_edits_survive_a_second_load(self):
		unit = frappe.db.get_value("CSS Organizational Unit", {"unit_code": "FPP"}, "name")
		frappe.db.set_value("CSS Organizational Unit", unit, "unit_name", "Renamed By Admin")
		s.load_starter_data(COMPANY, commit=False)
		self.assertEqual(frappe.db.get_value("CSS Organizational Unit", unit, "unit_name"), "Renamed By Admin")
		frappe.db.set_value("CSS Organizational Unit", unit, "unit_name", "Food Packaging and Processing")

	def test_units_have_a_company_and_warehouses_have_owners(self):
		for _n, code, unit_type, _p in s.UNITS:
			row = frappe.db.get_value("CSS Organizational Unit", {"unit_code": code}, ["company", "unit_type"], as_dict=True)
			self.assertTrue(row, code)
			if unit_type != "Group":
				self.assertEqual(row.company, COMPANY)
		owned = frappe.get_all("Warehouse", filters={"warehouse_name": ["like", "% FPP"]}, fields=["css_organizational_unit"])
		self.assertTrue(owned and all(w.css_organizational_unit for w in owned))

	def test_placeholders_are_labelled_and_tolerance_is_admin_approved(self):
		self.assertTrue(frappe.db.exists("Item", "STARTER Finished Product FPP"))
		tol = frappe.get_all("CSS Loss Tolerance", filters={"company": COMPANY, "docstatus": 1}, fields=["tolerance_percent"])
		self.assertTrue(tol)

	def test_only_admins_can_load_or_remove(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				s.load_starter_data(COMPANY, commit=False)
			with self.assertRaises(frappe.PermissionError):
				s.remove_starter_data(commit=False)
		finally:
			frappe.set_user("Administrator")

	def test_remove_keeps_what_is_in_use_and_reload_restores_the_rest(self):
		# a Material Request raised for the Feed Mill unit uses it, so that unit has to be kept
		request = frappe.get_doc({"doctype": "Material Request", "material_request_type": "Purchase", "company": COMPANY,
			"transaction_date": frappe.utils.nowdate(), "schedule_date": frappe.utils.nowdate(),
			"items": [{"item_code": "STARTER Raw Material Feed", "qty": 1, "uom": "Kg", "stock_uom": "Kg",
				"conversion_factor": 1, "schedule_date": frappe.utils.nowdate(),
				"warehouse": "Raw Materials FM - " + frappe.db.get_value("Company", COMPANY, "abbr")}]}).insert(ignore_permissions=True)
		out = s.remove_starter_data(commit=False)
		self.assertGreater(out["removed"], 0)
		kept = [r["name"] for r in out["results"] if r["status"].startswith("kept")]
		# the request belongs to a starter unit, so that unit (and its parents) stay, with the reason given
		self.assertIn("FM-PRD", kept)
		self.assertTrue(frappe.db.exists("CSS Organizational Unit", "FM-PRD"))
		# anything the practice run uses must still be there, with the reason given
		for r in out["results"]:
			if r["status"].startswith("kept"):
				self.assertTrue(r.get("why"))
		request.reload()
		frappe.delete_doc("Material Request", request.name, force=1, ignore_permissions=True)
		restored = s.load_starter_data(COMPANY, commit=False)
		self.assertGreater(restored["created"], 0)
		self.assertEqual(s.load_starter_data(COMPANY, commit=False)["created"], 0)


class TestManufactureEntryUsesSubstituteCheck(FrappeTestCase):
	"""A Manufacture entry consumes materials too, so it cannot be used to bypass the substitute check."""

	def entry(self, rows):
		class FakeEntry:
			def __init__(self, values):
				self.__dict__.update(values)

			def get(self, key, default=None):
				return self.__dict__.get(key, default)

		doc = FakeEntry({"purpose": "Manufacture", "work_order": "WO-1", "is_return": 0, "company": COMPANY,
			"posting_date": "2026-06-01"})
		doc.items = [frappe._dict(row) for row in rows]
		return doc

	def run_check(self, doc, planned=("BEANS",), approvals=()):
		from unittest.mock import patch

		from css_group_core.substitution import validate_stock_entry_substitutes

		def fake(doctype, **kwargs):
			if doctype == "Work Order Item":
				return [frappe._dict(item_code=i) for i in planned]
			return [frappe._dict(**a) for a in approvals]

		with patch("frappe.get_all", side_effect=fake):
			validate_stock_entry_substitutes(doc)

	def test_unapproved_material_consumed_by_a_manufacture_entry_is_refused(self):
		doc = self.entry([{"item_code": "GNC", "s_warehouse": "Store"},
			{"item_code": "FEED", "t_warehouse": "FG", "is_finished_item": 1}])
		with self.assertRaises(frappe.ValidationError):
			self.run_check(doc)

	def test_planned_material_and_the_finished_row_pass(self):
		doc = self.entry([{"item_code": "BEANS", "s_warehouse": "Store"},
			{"item_code": "FEED", "t_warehouse": "FG", "is_finished_item": 1},
			{"item_code": "BRAN", "t_warehouse": "FG"}])  # a by-product has no source warehouse
		self.run_check(doc)


class TestPracticeRun(FrappeTestCase):
	"""The practice run goes through the real chain, and the phone page works on it."""

	@classmethod
	def tearDownClass(cls):
		_clean_up_starter_data()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			self.skipTest("needs the CSS Group company")
		s.load_starter_data(COMPANY, commit=False)

	def test_practice_run_is_built_once_through_the_real_chain(self):
		first = s.load_demo_run(COMPANY, commit=False)
		again = s.load_demo_run(COMPANY, commit=False)
		self.assertEqual([r for r in again["results"] if r["status"] == "created"], [])
		self.assertTrue(first["work_order"] and first["job_card"])
		run = frappe.get_doc("CSS Manufacturing Run", {"run_code": "STARTER-RUN-FPP-001"})
		self.assertEqual(run.work_order, first["work_order"])
		self.assertEqual(run.job_card, first["job_card"])
		self.assertEqual(frappe.db.get_value("Work Order", run.work_order, "docstatus"), 1)
		self.assertTrue(run.good_output_qty > 0)

	def test_a_supervisor_can_log_downtime_on_the_practice_run_from_the_phone_page(self):
		from datetime import timedelta

		from css_group_core.offline_entry import submit_offline_entries
		from css_group_core.offline_review import review_offline_entry

		s.load_demo_run(COMPANY, commit=False)
		run = frappe.get_doc("CSS Manufacturing Run", {"run_code": "STARTER-RUN-FPP-001"})
		before = len(run.downtime_events)
		reason = frappe.db.get_value("CSS Downtime Reason", {"category": "Power", "is_enabled": 1}, "name")
		moment = frappe.utils.get_datetime(run.actual_start) + timedelta(minutes=30)
		client_id = "starter-" + frappe.generate_hash(length=8)
		submit_offline_entries([{"client_id": client_id, "entry_type": "Downtime", "entered_at": str(moment),
			"payload": {"run": run.name, "reason": reason, "minutes": "10", "details": "practice"}}])
		entry = frappe.db.get_value("CSS Offline Entry", {"client_id": client_id}, "name")
		self.assertEqual(review_offline_entry(entry, "Applied"), "Applied")
		run.reload()
		self.assertEqual(len(run.downtime_events), before + 1)
		self.assertGreaterEqual(run.total_downtime_minutes, 10)

	def test_plan_snapshot_is_verified_and_a_plan_rule_stops_the_practice_builder_with_a_clear_message(self):
		from frappe.utils import add_days, nowdate
		from css_group_core.configuration_snapshot import parse_and_verify_snapshot

		s.load_demo_run(COMPANY, commit=False)
		plan = frappe.get_doc("CSS Production Plan", {"plan_code": frappe.db.get_value(
			"CSS Production Plan", {"plan_name": ["like", "Starter practice plan%"]}, "plan_code")})
		payload = parse_and_verify_snapshot(plan.configuration_snapshot, plan.configuration_snapshot_hash)
		self.assertTrue(payload)

		# once an administrator switches on a plan approval rule, plans can no longer be submitted without a request
		frappe.db.set_value("CSS Production Plan", plan.name, "docstatus", 0)
		frappe.db.set_value("CSS Production Plan", plan.name, "configuration_snapshot", None)
		frappe.get_doc({"doctype": "CSS Approval Workflow Rule", "rule_code": "SR-PLAN", "reference_doctype": "CSS Production Plan",
			"company": COMPANY, "approval_role": "CSS Production Approver",
			"valid_from": add_days(nowdate(), -1), "valid_to": add_days(nowdate(), 30)}).insert(ignore_permissions=True)
		frappe.db.set_value("CSS Approval Workflow Rule", {"rule_code": "SR-PLAN"}, "docstatus", 1)
		try:
			with self.assertRaises(frappe.ValidationError) as ctx:
				s.load_demo_run(COMPANY, commit=False)
			self.assertIn("approval rule", str(ctx.exception).lower())
		finally:
			frappe.db.delete("CSS Approval Workflow Rule", {"rule_code": "SR-PLAN"})


class TestLoadAllDefaults(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		_clean_up_starter_data()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			self.skipTest("needs the CSS Group company")

	def test_one_step_sets_everything_up_and_switches_nothing_on(self):
		frappe.db.delete("CSS Approval Workflow Rule")
		frappe.db.delete("CSS KPI Definition")
		settings = frappe.get_doc("CSS Policy Settings")
		settings.rows = []
		settings.save()
		out = s.load_all_defaults(COMPANY, commit=False)
		self.assertGreater(out["starter_created"], 0)
		self.assertEqual(out["kpis_created"], 8)
		self.assertGreaterEqual(out["policy_rows_created"], 8)
		self.assertTrue(out["practice_run"] and out["practice_run"]["work_order"])
		self.assertEqual(frappe.db.count("CSS Approval Workflow Rule", {"docstatus": 1}), 0)  # policy is filled in, not switched on
		self.assertTrue(frappe.db.get_single_value("CSS Policy Settings", "company"))

	def test_running_it_again_changes_nothing_and_keeps_edits(self):
		s.load_all_defaults(COMPANY, commit=False)
		frappe.db.set_value("CSS KPI Definition", "runs", "label", "Batches run")
		again = s.load_all_defaults(COMPANY, commit=False)
		self.assertEqual((again["starter_created"], again["kpis_created"], again["policy_rows_created"]), (0, 0, 0))
		self.assertEqual(frappe.db.get_value("CSS KPI Definition", "runs", "label"), "Batches run")

	def test_the_assistant_proposes_it_for_an_administrator_but_does_not_run_it(self):
		from css_group_core import assistant

		frappe.db.set_single_value("CSS Assistant Settings", "allow_actions", 1)
		settings = assistant.get_settings()
		for text in ("set up everything with the proposed defaults", "load all defaults"):
			result = assistant.local_answer(text, "admin", settings)
			ids = [p["action_id"] for p in result.get("pending", [])]
			self.assertIn("load_all_defaults", ids, text)
		self.assertNotIn("load_all_defaults", [p["action_id"] for p in assistant.local_answer("load all defaults", "user", settings).get("pending", [])])
