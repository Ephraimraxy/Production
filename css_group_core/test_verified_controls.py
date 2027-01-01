"""End-to-end checks of controls the agreement relies on: output while stopped, negative stock, report status, ready-check gate."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import report_status, shift_readiness
from css_group_core.css_group_core.doctype.css_manufacturing_run import css_manufacturing_run as run_module
from css_group_core.integrity import evaluate_integrity_flags

RUN = run_module.CSSManufacturingRun


def codes(flags):
	return {f["code"] for f in flags}


class TestStoppedOutputRule(FrappeTestCase):
	def test_output_while_machine_was_stopped_is_flagged(self):
		flags = evaluate_integrity_flags(good_qty=437, actual_minutes=480, downtime_minutes=480)
		self.assertIn("OUTPUT_WHILE_STOPPED", codes(flags))

	def test_normal_run_is_not_flagged_and_capacity_uses_running_time(self):
		self.assertNotIn("OUTPUT_WHILE_STOPPED", codes(evaluate_integrity_flags(good_qty=437, actual_minutes=480, downtime_minutes=60)))
		# 100/h machine, 480 min with 420 stopped = 60 running minutes -> ceiling 105
		self.assertIn("OVER_CAPACITY", codes(evaluate_integrity_flags(good_qty=437, actual_minutes=480, downtime_minutes=420, ideal_rate_per_hour=100)))
		self.assertNotIn("OVER_CAPACITY", codes(evaluate_integrity_flags(good_qty=437, actual_minutes=480, downtime_minutes=0, ideal_rate_per_hour=100)))


class TestRealRecords(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("CSS Policy Settings", "require_shift_ready_check", 0)
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		import uuid

		from css_group_core.downtime_reasons import ensure_downtime_reasons

		frappe.set_user("Administrator")
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		self.assertTrue(self.company, "The CSS Group Company must exist on the test site.")
		ensure_downtime_reasons()
		tag = uuid.uuid4().hex[:8].upper()

		def unit(kind, code, parent, company):
			return frappe.get_doc({"doctype": "CSS Organizational Unit", "unit_code": f"VER-{tag}-{code}", "unit_name": f"VER {tag} {code}",
				"unit_type": kind, "parent_unit": parent, "company": company}).insert(ignore_permissions=True).name

		root = frappe.db.get_value("CSS Organizational Unit", {"unit_type": "Company", "company": self.company}, "name")
		if not root:
			root = unit("Company", "C", unit("Group", "G", None, None), self.company)
		self.unit = unit("Factory", "F", root, self.company)

	def make_run(self, code, good, date, downtime=(), pattern=None):
		patches = [patch.object(RUN, n) for n in ("validate_work_order", "validate_job_card", "validate_stock_entries", "validate_outputs")]
		patches += [patch.object(RUN, "get_validated_rate_per_hour", return_value=60),
			patch("frappe.model.document.Document._validate_mandatory"), patch("frappe.model.document.Document._validate_links")]
		for p in patches:
			p.start()
		try:
			reason = frappe.db.get_value("CSS Downtime Reason", {"is_enabled": 1}, "name")
			doc = frappe.get_doc({"doctype": "CSS Manufacturing Run", "run_code": code, "company": self.company, "css_organizational_unit": self.unit,
				"shift_date": date, "actual_start": f"{date} 08:00:00", "actual_end": f"{date} 16:00:00", "actual_completed_qty": good,
				"good_output_qty": good, "actual_operator_count": 4, "workstation": "VERIFY-WS",
				"downtime_events": [{"cause": reason, "from_time": f"{date} {a}", "to_time": f"{date} {b}"} for a, b in downtime]})
			doc.flags.ignore_links = True
			doc.flags.ignore_mandatory = True
			doc.insert(ignore_permissions=True)
		finally:
			for p in patches:
				p.stop()
		return doc

	def test_a_real_run_with_the_machine_stopped_all_shift_carries_the_flag(self):
		doc = self.make_run("VERIFY-STOP-1", 437, "2031-04-01", downtime=[("08:00:00", "16:00:00")])
		self.assertIn("OUTPUT_WHILE_STOPPED", doc.integrity_flags)

	def test_report_status_on_real_runs(self):
		clean = self.make_run("VERIFY-ST-1", 437, "2031-04-02")
		flagged = self.make_run("VERIFY-ST-2", 400, "2031-04-03")  # round figure
		rows = [{"name": r.name, "docstatus": r.docstatus, "integrity_flag_count": r.integrity_flag_count} for r in (clean, flagged)]
		self.assertEqual(report_status.statuses_for(rows), {clean.name: "Draft", flagged.name: "Draft"})
		for r in rows:
			r["docstatus"] = 1
		result = report_status.statuses_for(rows)
		self.assertEqual(result[clean.name], "Flagged" if clean.integrity_flag_count else "Submitted")
		self.assertEqual(result[flagged.name], "Flagged")
		self.assertGreaterEqual(report_status.counts(rows)["Flagged"], 1)

	def test_ready_check_gates_a_real_run_submission(self):
		frappe.db.set_single_value("CSS Policy Settings", "require_shift_ready_check", 1)
		doc = self.make_run("VERIFY-GATE-1", 437, "2031-04-04")
		patches = [patch.object(RUN, "get_validated_rate_per_hour", return_value=60), patch.object(RUN, "validate_work_order"),
			patch.object(RUN, "validate_job_card"), patch.object(RUN, "validate_stock_entries"), patch.object(RUN, "validate_outputs"),
			patch("frappe.model.document.Document._validate_mandatory"), patch("frappe.model.document.Document._validate_links")]
		for p in patches:
			p.start()
		try:
			doc.flags.ignore_links = True
			with self.assertRaises(frappe.ValidationError) as ctx:
				doc.submit()
			self.assertIn("pre-shift ready check", str(ctx.exception))
			self.assertEqual(frappe.db.get_value("CSS Manufacturing Run", doc.name, "docstatus"), 0)
			check = frappe.get_doc({"doctype": "CSS Shift Readiness Check", "company": self.company, "css_organizational_unit": self.unit,
				"workstation": doc.workstation, "shift_date": doc.shift_date, "machine_ready": 1, "materials_ready": 1, "workers_ready": 1, "safety_ready": 1})
			check.flags.ignore_links = True
			check.insert(ignore_permissions=True)
			check.submit()
			doc.reload()
			doc.flags.ignore_links = True
			doc.submit()
			self.assertEqual(frappe.db.get_value("CSS Manufacturing Run", doc.name, "docstatus"), 1)
		finally:
			for p in patches:
				p.stop()

	def test_stock_cannot_go_below_zero(self):
		"""The site setting is off, but ERPNext lets each item override it: so use an item without the override, and
		check the readiness checklist reports any item that has it."""
		self.assertFalse(frappe.db.get_single_value("Stock Settings", "allow_negative_stock"))
		from erpnext.stock.doctype.stock_entry.stock_entry_utils import make_stock_entry

		warehouse = frappe.db.get_value("Warehouse", {"is_group": 0, "company": self.company}, "name")
		if not warehouse:
			self.skipTest("no warehouse on this site")
		item = frappe.get_doc({"doctype": "Item", "item_code": "VERIFY-NEG-ITEM", "item_name": "Verify negative", "item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
			"stock_uom": "Nos", "is_stock_item": 1, "allow_negative_stock": 0}).insert(ignore_permissions=True)
		make_stock_entry(item_code=item.name, target=warehouse, qty=10, basic_rate=5, company=self.company)
		with self.assertRaises(frappe.ValidationError) as ctx:
			make_stock_entry(item_code=item.name, source=warehouse, qty=11, company=self.company)
		self.assertIn("needed", str(ctx.exception).lower())

	def test_checklist_names_items_allowed_to_go_negative(self):
		from css_group_core import accounts_setup

		frappe.get_doc({"doctype": "Item", "item_code": "VERIFY-NEG-ITEM-2", "item_name": "Verify override", "item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
			"stock_uom": "Nos", "is_stock_item": 1, "allow_negative_stock": 1}).insert(ignore_permissions=True)
		rows = {r["check"]: r for r in accounts_setup.readiness(self.company)}
		row = rows["Stock cannot go below zero"]
		self.assertEqual(row["status"], "Needs CSS")
		self.assertIn("own Allow Negative Stock", row["seen"])

	def test_cost_per_unit_costs_labour_from_the_rate_and_says_what_is_missing(self):
		from css_group_core import workforce

		doc = self.make_run("VERIFY-COST-1", 400, "2031-05-05")
		frappe.db.set_value("CSS Manufacturing Run", doc.name, "docstatus", 1)
		frappe.db.set_single_value("CSS Attendance Settings", "labour_rate_per_hour", 0)
		row = next(r for r in workforce.cost_rows(self.company, "2031-05-01", "2031-05-10") if r["unit"] == self.unit)
		self.assertIsNone(row["labour_cost"])
		self.assertEqual(row["complete"], "No")
		self.assertIn("set the rate", row["not_costed"])
		frappe.db.set_single_value("CSS Attendance Settings", "labour_rate_per_hour", 100)
		row = next(r for r in workforce.cost_rows(self.company, "2031-05-01", "2031-05-10") if r["unit"] == self.unit)
		self.assertEqual(row["labour_cost"], 4 * 8 * 100)  # 4 operators x 8 hours x 100
		self.assertEqual(row["cost_per_unit"], round(3200 / 400, 4))
		self.assertIn("materials", row["not_costed"])
		frappe.db.set_single_value("CSS Attendance Settings", "labour_rate_per_hour", 0)

	def test_release_checklist_is_seeded_tested_and_demands_evidence(self):
		from css_group_core import release_readiness as rr

		rr.ensure_default()
		doc = frappe.get_doc("CSS Release Readiness")
		keys = {r.item_key for r in doc.items}
		self.assertEqual(keys, {i[0] for i in rr.ITEMS})
		# the placeholder contact email is not acceptable
		doc.save()
		doc.reload()
		self.assertEqual({r.item_key: r for r in doc.items}["contact_email"].status, "Not started")
		# a person cannot pass an automatic line by hand
		for r in doc.items:
			if r.item_key == "rms_attendance":
				r.status = "Passed"
		doc.save()
		doc.reload()
		if not frappe.db.count("CSS Attendance Record", {"source": "CSS-RMS Fingerprint"}):
			self.assertNotEqual({r.item_key: r for r in doc.items}["rms_attendance"].status, "Passed")
		# a manual line needs evidence and an owner
		for r in doc.items:
			if r.item_key == "kpi_targets":
				r.status = "Passed"
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		doc = frappe.get_doc("CSS Release Readiness")
		for r in doc.items:
			if r.item_key == "kpi_targets":
				r.status, r.evidence, r.owner_name = "Passed", "Dr Eniloa confirmed on 2031-01-02", "Head of Operations"
		doc.save()
		self.assertRegex(doc.summary, r"^\d+ of \d+ passed")

	def test_configuration_changes_report_shows_who_changed_a_shift(self):
		from css_group_core import config_changes
		from css_group_core.downtime_reasons import ensure_downtime_reasons

		ensure_downtime_reasons()
		reason = frappe.db.get_value("CSS Downtime Reason", {}, "name")
		doc = frappe.get_doc("CSS Downtime Reason", reason)
		doc.description = (doc.description or "") + " changed by the verification test"
		doc.save(ignore_permissions=True, ignore_version=False)  # tests skip the change log unless asked
		rows = config_changes.rows(frappe.utils.nowdate(), frappe.utils.nowdate(), "CSS Downtime Reason")
		self.assertTrue(any(r["record"] == reason and "description" in r["change"] for r in rows), rows[:2])
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			config_changes.rows(frappe.utils.nowdate(), frappe.utils.nowdate())

	def test_a_new_year_gets_its_fiscal_year_by_itself(self):
		from css_group_core import accounts_setup

		company = "Year Roll Test Co"
		accounts_setup.setup_basics(company, commit=False)
		name, created = accounts_setup.ensure_fiscal_year(company)  # already covered by setup
		self.assertFalse(created)
		frappe.db.sql("delete from `tabFiscal Year Company` where company = %s", company)
		frappe.db.sql("update `tabFiscal Year` set disabled = 1 where name = %s", name)
		made = accounts_setup.roll_fiscal_year(commit=False)
		covered = accounts_setup.ensure_fiscal_year(company)
		self.assertFalse(covered[1])
		self.assertTrue(made is not None)
