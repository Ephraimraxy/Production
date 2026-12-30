"""Items from the agreement that were promised but not on a screen: reorder, staffing, overtime, report status,
pre-shift ready check, auditor role, clickable dashboard figures."""

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import auditor, management_dashboard, report_status, shift_readiness, stock_controls, workforce
from css_group_core.test_security_review import make_user, remove_users


class TestPureRules(FrappeTestCase):
	def test_reorder_rule(self):
		# daily use 10, lead 5 days, safety 20 -> point 70
		self.assertEqual(stock_controls.reorder_status(60, 10, 5, 20), (70, 6, "Reorder now"))
		self.assertEqual(stock_controls.reorder_status(100, 10, 5, 20)[2], "Getting low")
		self.assertEqual(stock_controls.reorder_status(500, 10, 5, 20)[2], "OK")
		self.assertEqual(stock_controls.reorder_status(5, 0, 5, 20)[2], "No recent use")
		self.assertEqual(stock_controls.reorder_status(5, 10, 0, 0)[2], "Set lead time")

	def test_overtime_counts_only_time_beyond_the_standard_day(self):
		rows = [{"employee": "A", "date": "2026-01-01", "minutes_present": 600}, {"employee": "A", "date": "2026-01-02", "minutes_present": 480},
			{"employee": "B", "date": "2026-01-01", "minutes_present": 300}]
		out = workforce.overtime_summary(rows, 480)
		self.assertEqual(out[0]["employee"], "A")
		self.assertEqual((out[0]["overtime_hours"], out[0]["overtime_days"], out[0]["longest_day_hours"]), (2.0, 1, 10.0))
		self.assertEqual(out[1]["overtime_hours"], 0)

	def test_staffing_advice(self):
		self.assertEqual(workforce.staffing_advice(6, 4), "More people than needed")
		self.assertEqual(workforce.staffing_advice(3, 4), "Fewer people than needed")
		self.assertEqual(workforce.staffing_advice(4, 4), "About right")
		self.assertEqual(workforce.staffing_advice(4, 0), "Set operators needed")

	def test_report_status_ladder(self):
		s = report_status.report_status
		self.assertEqual(s(0), "Draft")
		self.assertEqual(s(1), "Submitted")
		self.assertEqual(s(1, 2), "Flagged")
		self.assertEqual(s(1, 0, {"docstatus": 0, "exceptions": 0}), "Under review")
		self.assertEqual(s(1, 0, {"docstatus": 0, "exceptions": 1}), "Flagged")
		self.assertEqual(s(1, 3, {"docstatus": 1, "exceptions": 1}), "Approved")
		self.assertEqual(s(1, 0, {"docstatus": 2}), "Returned")
		self.assertEqual(s(2), "Returned")


class TestSystem(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_reports_run_for_the_administrator(self):
		from css_group_core.assistant_tools import default_company
		from css_group_core.css_group_core.report.css_cost_per_unit import css_cost_per_unit
		from css_group_core.css_group_core.report.css_overtime import css_overtime
		from css_group_core.css_group_core.report.css_staffing_and_output import css_staffing_and_output
		from css_group_core.css_group_core.report.css_stock_reorder import css_stock_reorder
		from css_group_core.css_group_core.report.css_stock_turnover import css_stock_turnover

		for module in (css_cost_per_unit, css_overtime, css_staffing_and_output, css_stock_reorder, css_stock_turnover):
			columns, rows, *_ = module.execute({"company": default_company()})
			self.assertTrue(columns)
			self.assertIsInstance(rows, list)

	def test_reorder_rows_use_real_stock_and_flag_a_low_item(self):
		from css_group_core.assistant_tools import default_company

		company = default_company()
		rows = stock_controls.reorder_rows(company)
		for r in rows:
			self.assertIn(r["status"], ("Reorder now", "Getting low", "Set lead time", "OK", "No recent use"))
		self.assertEqual(stock_controls.items_to_reorder(company), sum(1 for r in rows if r["status"] == "Reorder now"))

	def test_dashboard_tiles_open_the_records_behind_them(self):
		from css_group_core.assistant_tools import default_company

		data = management_dashboard.get_dashboard(default_company())
		self.assertTrue(data["tiles"])
		with_route = [t for t in data["tiles"] if t.get("route")]
		self.assertTrue(with_route, "tiles should link to their records")
		for t in with_route:
			self.assertTrue(t["route"].startswith("/app/"))
		self.assertEqual(set(data["report_statuses"]), set(report_status.LADDER))

	def test_the_ready_check_gates_submission_only_when_switched_on(self):
		run = frappe._dict(company="C", workstation="W", shift_date="2026-02-02", shift_pattern=None)
		frappe.db.set_single_value("CSS Policy Settings", "require_shift_ready_check", 0)
		shift_readiness.require_check(run)  # off: nothing happens
		frappe.db.set_single_value("CSS Policy Settings", "require_shift_ready_check", 1)
		with self.assertRaises(frappe.ValidationError):
			shift_readiness.require_check(run)
		frappe.db.set_single_value("CSS Policy Settings", "require_shift_ready_check", 0)

	def test_a_ready_check_cannot_be_submitted_until_everything_is_ticked(self):
		from css_group_core.shift_readiness import CHECKS

		doc = frappe.new_doc("CSS Shift Readiness Check")
		doc.update({"company": "X", "css_organizational_unit": "Y", "workstation": "Z", "shift_date": "2026-02-02", "machine_ready": 1})
		with self.assertRaises(frappe.ValidationError) as ctx:
			doc.before_submit()
		self.assertIn("Still to confirm", str(ctx.exception))
		for field, _label in CHECKS:
			doc.set(field, 1)
		doc.before_submit()
		self.assertEqual(doc.confirmed_by, "Administrator")

	def test_auditor_can_read_but_never_change(self):
		self.assertTrue(frappe.db.exists("Role", auditor.ROLE))
		user = make_user("auditor-gap", [auditor.ROLE])
		for doctype in ("CSS Manufacturing Run", "CSS Safety Incident", "CSS Production Plan", "CSS Shift Readiness Check"):
			self.assertTrue(frappe.has_permission(doctype, "read", user=user), doctype)
			for ptype in ("write", "create", "delete", "submit", "cancel"):
				self.assertFalse(frappe.has_permission(doctype, ptype, user=user), f"{doctype} {ptype}")

	def test_auditor_sees_every_unit_and_others_do_not(self):
		from css_group_core.permissions import _scoped_document_query

		auditor_user = make_user("auditor-two", [auditor.ROLE])
		plain = make_user("plain-gap", ["CSS Core User"])
		self.assertIsNone(_scoped_document_query("CSS Manufacturing Run", auditor_user))
		self.assertIsNotNone(_scoped_document_query("CSS Manufacturing Run", plain))
		self.assertTrue(auditor.sees_every_unit(auditor_user, "read"))
		self.assertFalse(auditor.sees_every_unit(auditor_user, "write"))

	def test_overtime_report_reads_real_attendance_rows(self):
		frappe.db.set_single_value("CSS Attendance Settings", "attendance_source", "Production App Records")
		for emp, minutes in (("OT-ZED", 660), ("OT-YAK", 450)):
			frappe.get_doc({"doctype": "CSS Attendance Record", "employee_ref": emp, "attendance_date": "2031-03-03",
				"minutes_present": minutes, "source": "Production App Records"}).insert(ignore_permissions=True)
		rows, source = workforce.overtime_rows("2031-03-01", "2031-03-05")
		self.assertEqual(source, "Production App Records")
		by = {r["employee"]: r for r in rows}
		self.assertEqual(by["OT-ZED"]["overtime_hours"], 3.0)
		self.assertEqual(by["OT-YAK"]["overtime_hours"], 0)
