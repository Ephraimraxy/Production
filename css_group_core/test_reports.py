"""Tests for the Downtime Analysis, Maintenance Due and Run Performance reports and their numbers.

The first half tests the pure calculations with made-up figures (no database). The second half
inserts a little made-up data and checks what the reports return, including that a user scoped to
one organizational unit never sees another unit's rows.
"""
import uuid
from datetime import date
from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from css_group_core import management, reports_kpi
from css_group_core.css_group_core.doctype.css_manufacturing_run import css_manufacturing_run as run_module
from css_group_core.css_group_core.report.css_downtime_analysis import css_downtime_analysis
from css_group_core.css_group_core.report.css_maintenance_due import css_maintenance_due
from css_group_core.css_group_core.report.css_run_performance import css_run_performance
from css_group_core.downtime_reasons import ensure_downtime_reasons
from css_group_core.operational_events import CSSMaintenanceEvent

TODAY = date(2026, 12, 15)


class TestDowntimeAnalysisCalculations(TestCase):
	def test_no_events_gives_no_rows_and_no_chart(self):
		rows = reports_kpi.downtime_analysis_rows([], {})
		self.assertEqual(rows, [])
		self.assertIsNone(reports_kpi.downtime_chart(rows))
		self.assertEqual(reports_kpi.downtime_analysis_rows(None, None), [])
		self.assertEqual(reports_kpi.downtime_total_hours(None), 0)

	def test_groups_by_category_and_reason_with_shares(self):
		events = [
			{"cause": "Grid failure", "duration_minutes": 90},
			{"cause": "Grid failure", "duration_minutes": 30},
			{"cause": "Belt jam", "duration_minutes": 60},
			{"cause": "Belt jam", "duration_minutes": 60},
		]
		rows = reports_kpi.downtime_analysis_rows(events, {"Grid failure": "Power", "Belt jam": "Machine"})
		categories = [r for r in rows if r["indent"] == 0]
		self.assertEqual({r["category"] for r in categories}, {"Machine", "Power"})
		power = next(r for r in categories if r["category"] == "Power")
		machine = next(r for r in categories if r["category"] == "Machine")
		self.assertEqual((power["events"], power["hours_lost"], power["share_percent"]), (2, 2.0, 50.0))
		self.assertEqual((machine["events"], machine["hours_lost"], machine["share_percent"]), (2, 2.0, 50.0))
		self.assertEqual(sum(r["share_percent"] for r in categories), 100.0)
		reason = next(r for r in rows if r["reason"] == "Grid failure")
		self.assertEqual((reason["category"], reason["events"], reason["hours_lost"]), ("Power", 2, 2.0))

	def test_biggest_loss_comes_first_and_reasons_follow_their_category(self):
		events = [
			{"cause": "A", "duration_minutes": 10},
			{"cause": "B", "duration_minutes": 120},
			{"cause": "C", "duration_minutes": 30},
		]
		rows = reports_kpi.downtime_analysis_rows(events, {"A": "Power", "B": "Machine", "C": "Machine"})
		self.assertEqual(
			[(r["category"], r["reason"]) for r in rows],
			[("Machine", None), ("Machine", "B"), ("Machine", "C"), ("Power", None), ("Power", "A")],
		)

	def test_unknown_or_missing_category_is_uncategorised(self):
		events = [
			{"cause": "Deleted reason", "duration_minutes": 60},
			{"cause": "No category", "duration_minutes": 60},
			{"cause": None, "duration_minutes": 60},
		]
		rows = reports_kpi.downtime_analysis_rows(events, {"No category": None})
		categories = [r for r in rows if r["indent"] == 0]
		self.assertEqual(len(categories), 1)
		self.assertEqual(categories[0]["category"], "Uncategorised")
		self.assertEqual(categories[0]["events"], 3)
		self.assertEqual(categories[0]["share_percent"], 100.0)
		self.assertIn("Unspecified reason", [r["reason"] for r in rows])

	def test_zero_and_missing_durations_do_not_divide_by_zero(self):
		events = [{"cause": "A", "duration_minutes": 0}, {"cause": "A", "duration_minutes": None}]
		rows = reports_kpi.downtime_analysis_rows(events, {"A": "Power"})
		self.assertEqual(rows[0]["events"], 2)
		self.assertEqual(rows[0]["hours_lost"], 0)
		self.assertEqual(rows[0]["share_percent"], 0)

	def test_negative_duration_is_treated_as_zero(self):
		rows = reports_kpi.downtime_analysis_rows([{"cause": "A", "duration_minutes": -30}], {"A": "Power"})
		self.assertEqual(rows[0]["hours_lost"], 0)

	def test_hours_are_rounded_to_two_decimals(self):
		rows = reports_kpi.downtime_analysis_rows([{"cause": "A", "duration_minutes": 100}], {"A": "Power"})
		self.assertEqual(rows[0]["hours_lost"], 1.67)

	def test_chart_has_one_bar_per_category(self):
		rows = reports_kpi.downtime_analysis_rows(
			[{"cause": "A", "duration_minutes": 60}, {"cause": "B", "duration_minutes": 120}],
			{"A": "Power", "B": "Machine"},
		)
		chart = reports_kpi.downtime_chart(rows)
		self.assertEqual(chart["data"]["labels"], ["Machine", "Power"])
		self.assertEqual(chart["data"]["datasets"][0]["values"], [2.0, 1.0])

	def test_percent_of_handles_zero_and_bad_values(self):
		self.assertEqual(reports_kpi.percent_of(5, 0), 0.0)
		self.assertEqual(reports_kpi.percent_of(None, 10), 0.0)
		self.assertEqual(reports_kpi.percent_of("x", 10), 0.0)
		self.assertEqual(reports_kpi.percent_of(1, 3), 33.33)


class TestMaintenanceDueCalculations(TestCase):
	def event(self, **kwargs):
		return {
			"name": "EV-1",
			"asset": "ASSET-1",
			"lifecycle_status": "Open",
			"hours_status": None,
			"next_service_date": None,
			**kwargs,
		}

	def due(self, events, within_days=30, history=None):
		return reports_kpi.maintenance_due_rows(events, history if history is not None else events, TODAY, within_days)

	def test_no_events_gives_no_rows(self):
		self.assertEqual(self.due([]), [])
		self.assertEqual(reports_kpi.maintenance_due_rows(None, None, TODAY, 30), [])

	def test_hours_status_due_soon_and_overdue_are_listed_ok_is_not(self):
		rows = self.due(
			[
				self.event(name="A", asset="A1", hours_status="Overdue", hours_remaining=-5),
				self.event(name="B", asset="A2", hours_status="Due Soon", hours_remaining=4),
				self.event(name="C", asset="A3", hours_status="OK", hours_remaining=500),
			]
		)
		self.assertEqual([r["maintenance_event"] for r in rows], ["A", "B"])
		self.assertEqual(rows[0]["due_reason"], "Hours: Overdue")
		self.assertEqual(rows[0]["hours_remaining"], -5.0)

	def test_date_window_is_inclusive_and_past_dates_are_overdue(self):
		rows = self.due(
			[
				self.event(name="PAST", next_service_date="2026-12-01"),
				self.event(name="EDGE", next_service_date="2027-01-14"),
				self.event(name="BEYOND", next_service_date="2027-01-15"),
				self.event(name="TODAY", next_service_date="2026-12-15"),
			],
			within_days=30,
		)
		by_name = {r["maintenance_event"]: r for r in rows}
		self.assertEqual(set(by_name), {"PAST", "EDGE", "TODAY"})
		self.assertEqual(by_name["PAST"]["due_reason"], "Date: Overdue")
		self.assertEqual(by_name["PAST"]["days_to_due"], -14)
		self.assertEqual(by_name["TODAY"]["days_to_due"], 0)
		self.assertEqual(by_name["EDGE"]["days_to_due"], 30)

	def test_zero_day_window_only_shows_today_and_overdue(self):
		rows = self.due(
			[
				self.event(name="TODAY", next_service_date="2026-12-15"),
				self.event(name="TOMORROW", next_service_date="2026-12-16"),
			],
			within_days=0,
		)
		self.assertEqual([r["maintenance_event"] for r in rows], ["TODAY"])

	def test_closed_events_are_not_listed(self):
		rows = self.due(
			[
				self.event(name="DONE", lifecycle_status="Completed", hours_status="Overdue"),
				self.event(name="GONE", lifecycle_status=None, status="Cancelled", hours_status="Overdue"),
				self.event(name="LIVE", hours_status="Overdue"),
			]
		)
		self.assertEqual([r["maintenance_event"] for r in rows], ["LIVE"])

	def test_event_due_by_both_hours_and_date_shows_both_reasons(self):
		rows = self.due([self.event(hours_status="Due Soon", next_service_date="2026-12-20")])
		self.assertEqual(rows[0]["due_reason"], "Hours: Due Soon, Date: Due Soon")

	def test_overdue_comes_before_due_soon(self):
		rows = self.due(
			[
				self.event(name="SOON", asset="A1", next_service_date="2026-12-16"),
				self.event(name="LATE", asset="A2", next_service_date="2026-12-30", hours_status="Overdue"),
			]
		)
		self.assertEqual([r["maintenance_event"] for r in rows], ["LATE", "SOON"])

	def test_repair_kpis_average_and_total_per_asset(self):
		history = [
			{"asset": "A1", "minutes_to_start": 10, "total_repair_minutes": 60},
			{"asset": "A1", "minutes_to_start": 30, "total_repair_minutes": 120},
			{"asset": "A2", "minutes_to_start": None, "total_repair_minutes": None},
			{"asset": "A3", "minutes_to_start": 0, "total_repair_minutes": 0},
		]
		kpis = reports_kpi.repair_kpis_by_asset(history)
		self.assertEqual(kpis["A1"], {"avg_minutes_to_start": 20.0, "total_repair_minutes": 180.0, "repair_events": 2})
		self.assertIsNone(kpis["A2"]["avg_minutes_to_start"])
		self.assertEqual(kpis["A2"]["total_repair_minutes"], 0.0)
		# a genuine 0 minutes to start is an average of 0, not "missing"
		self.assertEqual(kpis["A3"]["avg_minutes_to_start"], 0.0)

	def test_repair_kpis_ignore_events_without_an_asset_and_handle_no_data(self):
		self.assertEqual(reports_kpi.repair_kpis_by_asset(None), {})
		self.assertEqual(reports_kpi.repair_kpis_by_asset([{"asset": None, "total_repair_minutes": 5}]), {})

	def test_due_rows_carry_their_assets_repair_figures_from_history(self):
		history = [{"asset": "A1", "minutes_to_start": 40, "total_repair_minutes": 90}]
		rows = self.due([self.event(asset="A1", hours_status="Overdue")], history=history)
		self.assertEqual(rows[0]["avg_minutes_to_start"], 40.0)
		self.assertEqual(rows[0]["total_repair_minutes"], 90.0)
		rows = self.due([self.event(asset="NEW", hours_status="Overdue")], history=history)
		self.assertIsNone(rows[0]["avg_minutes_to_start"])
		self.assertEqual(rows[0]["total_repair_minutes"], 0.0)

	def test_count_overdue_events_counts_open_overdue_only(self):
		events = [
			{"hours_status": "Overdue", "lifecycle_status": "Open"},
			{"hours_status": "Overdue", "lifecycle_status": "Completed"},
			{"hours_status": "Due Soon", "lifecycle_status": "Open"},
			{"hours_status": "Overdue", "lifecycle_status": None, "status": "In Progress"},
		]
		self.assertEqual(reports_kpi.count_overdue_events(events), 2)
		self.assertEqual(reports_kpi.count_overdue_events(None), 0)


class TestRunPerformanceCalculations(TestCase):
	def run_row(self, name, oee, flags=0, **kwargs):
		return {"name": name, "oee_percent": oee, "integrity_flag_count": flags, **kwargs}

	def test_no_runs(self):
		self.assertEqual(reports_kpi.run_performance_rows([]), [])
		self.assertEqual(reports_kpi.run_performance_rows(None), [])
		self.assertEqual(reports_kpi.count_flagged_runs(None), 0)
		self.assertEqual(reports_kpi.total_downtime_hours(None), 0)

	def test_worst_oee_first_and_missing_oee_last(self):
		rows = reports_kpi.run_performance_rows(
			[
				self.run_row("R-HIGH", 85),
				self.run_row("R-NONE", None),
				self.run_row("R-ZERO", 0),
				self.run_row("R-LOW", 40.5),
			]
		)
		self.assertEqual([r["manufacturing_run"] for r in rows], ["R-ZERO", "R-LOW", "R-HIGH", "R-NONE"])
		self.assertIsNone(rows[-1]["oee_percent"])
		self.assertEqual(rows[0]["oee_percent"], 0.0)

	def test_runs_with_the_same_oee_are_ordered_by_name(self):
		rows = reports_kpi.run_performance_rows([self.run_row("R-B", 50), self.run_row("R-A", 50)])
		self.assertEqual([r["manufacturing_run"] for r in rows], ["R-A", "R-B"])

	def test_flagged_only_filter(self):
		runs = [self.run_row("R-1", 50, flags=2), self.run_row("R-2", 60, flags=0), self.run_row("R-3", 70, flags=None)]
		self.assertEqual(len(reports_kpi.run_performance_rows(runs)), 3)
		flagged = reports_kpi.run_performance_rows(runs, flagged_only=True)
		self.assertEqual([r["manufacturing_run"] for r in flagged], ["R-1"])
		self.assertEqual(reports_kpi.count_flagged_runs(runs), 1)

	def test_run_without_downtime_shows_zero_hours(self):
		rows = reports_kpi.run_performance_rows([self.run_row("R-1", 50, total_downtime_minutes=None)])
		self.assertEqual(rows[0]["downtime_hours"], 0)
		rows = reports_kpi.run_performance_rows([self.run_row("R-1", 50, total_downtime_minutes=90)])
		self.assertEqual(rows[0]["downtime_hours"], 1.5)

	def test_parts_units_per_operator_and_flag_text_are_passed_through(self):
		rows = reports_kpi.run_performance_rows(
			[
				self.run_row(
					"R-1",
					50,
					flags=1,
					availability_percent=90,
					performance_percent=60,
					quality_percent=95,
					units_per_operator=100,
					integrity_flags="  ROUND_FIGURE: round number\n",
				)
			]
		)
		row = rows[0]
		self.assertEqual(
			(row["availability_percent"], row["performance_percent"], row["quality_percent"]), (90.0, 60.0, 95.0)
		)
		self.assertEqual(row["units_per_operator"], 100.0)
		self.assertEqual(row["integrity_flags"], "ROUND_FIGURE: round number")

	def test_missing_parts_stay_empty_not_zero(self):
		row = reports_kpi.run_performance_rows([self.run_row("R-1", None)])[0]
		self.assertIsNone(row["availability_percent"])
		self.assertIsNone(row["units_per_operator"])
		self.assertEqual(row["integrity_flags"], "")

	def test_total_downtime_hours(self):
		runs = [{"total_downtime_minutes": 30}, {"total_downtime_minutes": None}, {"total_downtime_minutes": 90}]
		self.assertEqual(reports_kpi.total_downtime_hours(runs), 2.0)

	def test_window_start_covers_the_given_number_of_days_ending_today(self):
		self.assertEqual(reports_kpi.window_start(date(2026, 12, 30), 30), date(2026, 12, 1))
		self.assertEqual(reports_kpi.window_start("2026-12-30", 1), date(2026, 12, 30))
		self.assertEqual(reports_kpi.window_start(date(2026, 12, 30), 0), date(2026, 12, 30))


class TestReportsWithData(FrappeTestCase):
	"""Made-up data in two units of one company; checks the reports' real output."""

	def setUp(self):
		frappe.set_user("Administrator")
		ensure_downtime_reasons()
		self.suffix = uuid.uuid4().hex[:8].upper()
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		self.assertTrue(self.company, "The CSS Group Company must exist on the test site.")
		self.created = {"CSS Manufacturing Run": [], "CSS Maintenance Event": [], "User": [], "CSS Organizational Unit Access": [], "CSS Organizational Unit": [], "CSS Downtime Reason": []}
		company = frappe.db.get_value(
			"CSS Organizational Unit", {"unit_type": "Company", "company": self.company}, "name"
		)
		if not company:
			group = self.make_unit("Group", "G", None, None)
			company = self.make_unit("Company", "C", group, self.company)
		self.factory_a = self.make_unit("Factory", "FA", company, self.company)
		self.factory_b = self.make_unit("Factory", "FB", company, self.company)
		self.power = frappe.db.get_value("CSS Downtime Reason", {"category": "Power", "is_enabled": 1}, "name")
		self.machine = frappe.db.get_value("CSS Downtime Reason", {"category": "Machine", "is_enabled": 1}, "name")
		self.assertTrue(self.power and self.machine)

	def tearDown(self):
		frappe.set_user("Administrator")
		for doctype in ("CSS Manufacturing Run", "CSS Maintenance Event", "CSS Organizational Unit Access", "User"):
			for name in reversed(self.created[doctype]):
				if frappe.db.exists(doctype, name):
					if doctype == "CSS Manufacturing Run":
						frappe.db.set_value(doctype, name, "docstatus", 0)
					frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)
		for name in self.created["CSS Downtime Reason"]:
			if frappe.db.exists("CSS Downtime Reason", name):
				frappe.delete_doc("CSS Downtime Reason", name, force=True, ignore_permissions=True)
		for name in reversed(self.created["CSS Organizational Unit"]):
			if frappe.db.exists("CSS Organizational Unit", name):
				frappe.delete_doc("CSS Organizational Unit", name, force=True, ignore_permissions=True)
		super().tearDown()

	# fixtures
	def make_unit(self, unit_type, code, parent, company):
		unit = frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit",
				"unit_code": f"RPT-TEST-{self.suffix}-{code}",
				"unit_name": f"RPT TEST {code}",
				"unit_type": unit_type,
				"parent_unit": parent,
				"company": company,
			}
		).insert(ignore_permissions=True)
		self.created["CSS Organizational Unit"].append(unit.name)
		return unit.name

	def make_user(self, unit, roles):
		email = f"rpt-test-{self.suffix}-{len(self.created['User'])}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Report Test",
				"user_type": "System User",
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
		self.created["User"].append(user.name)
		access = frappe.get_doc(
			{"doctype": "CSS Organizational Unit Access", "user": user.name, "css_organizational_unit": unit}
		).insert(ignore_permissions=True)
		self.created["CSS Organizational Unit Access"].append(access.name)
		return user.name

	def make_run(self, code, unit, downtime=(), good=380, flagged=False, submitted=True, shift_date="2026-12-01"):
		run_patches = [
			patch.object(run_module.CSSManufacturingRun, "validate_work_order"),
			patch.object(run_module.CSSManufacturingRun, "validate_job_card"),
			patch.object(run_module.CSSManufacturingRun, "validate_stock_entries"),
			patch.object(run_module.CSSManufacturingRun, "validate_outputs"),
			patch.object(run_module.CSSManufacturingRun, "get_validated_rate_per_hour", return_value=60),
			patch("frappe.model.document.Document._validate_mandatory"),
			patch("frappe.model.document.Document._validate_links"),
		]
		for p in run_patches:
			p.start()
		try:
			doc = frappe.get_doc(
				{
					"doctype": "CSS Manufacturing Run",
					"run_code": f"RPT-TEST-{self.suffix}-{code}",
					"company": self.company,
					"css_organizational_unit": unit,
					"shift_date": shift_date,
					"actual_start": f"{shift_date} 08:00:00",
					"actual_end": f"{shift_date} 16:00:00",
					"actual_completed_qty": good,
					"good_output_qty": good,
					"actual_operator_count": 4,
					# 400 is a round figure: the system raises an integrity flag by itself
					**({"actual_completed_qty": 400, "good_output_qty": 400} if flagged else {}),
					"downtime_events": [
						{
							"cause": cause,
							"from_time": f"{shift_date} {start}",
							"to_time": f"{shift_date} {end}",
							"duration_minutes": minutes,
						}
						for cause, start, end, minutes in downtime
					],
				}
			)
			doc.flags.ignore_links = True
			doc.flags.ignore_mandatory = True
			doc.insert(ignore_permissions=True)
		finally:
			for p in run_patches:
				p.stop()
		self.created["CSS Manufacturing Run"].append(doc.name)
		if submitted:
			frappe.db.set_value("CSS Manufacturing Run", doc.name, "docstatus", 1)
		return doc.name

	def make_event(self, unit, asset, meter_current=None, next_service_date=None, minutes_to_start=None, repair=None, lifecycle="Open"):
		with (
			patch.object(CSSMaintenanceEvent, "validate_asset_unit"),
			patch("frappe.model.document.Document._validate_mandatory"),
			patch("frappe.model.document.Document._validate_links"),
		):
			values = {
				"doctype": "CSS Maintenance Event",
				"asset": asset,
				"company": self.company,
				"css_organizational_unit": unit,
				"event_type": "Preventive",
				"lifecycle_status": lifecycle,
			}
			if meter_current is not None:
				values.update({"meter_last": 0, "meter_interval": 100, "meter_current": meter_current})
			if next_service_date:
				values["next_service_date"] = next_service_date
			doc = frappe.get_doc(values)
			doc.flags.ignore_links = True
			doc.flags.ignore_mandatory = True
			doc.insert(ignore_permissions=True)
		# repair figures are derived from timestamps by the document; set the stored result directly
		updates = {}
		if minutes_to_start is not None:
			updates["minutes_to_start"] = minutes_to_start
		if repair is not None:
			updates["total_repair_minutes"] = repair
		if updates:
			frappe.db.set_value("CSS Maintenance Event", doc.name, updates)
		self.created["CSS Maintenance Event"].append(doc.name)
		return doc.name

	def filters(self, **extra):
		return {"company": self.company, "from_date": "2026-12-01", "to_date": "2026-12-31", **extra}

	# downtime analysis
	def test_downtime_report_totals_per_category_and_reason(self):
		self.make_run("D1", self.factory_a, downtime=[(self.power, "09:00:00", "10:00:00", 60), (self.machine, "11:00:00", "11:30:00", 30)])
		self.make_run("D2", self.factory_a, downtime=[(self.power, "09:00:00", "09:30:00", 30)])
		columns, rows, _msg, chart = css_downtime_analysis.execute(self.filters(css_organizational_unit=self.factory_a))
		self.assertTrue(columns)
		power = next(r for r in rows if r["category"] == "Power" and r["indent"] == 0)
		self.assertEqual((power["events"], power["hours_lost"]), (2, 1.5))
		total = rows[-1]
		self.assertEqual((total["events"], total["hours_lost"], total["share_percent"]), (3, 2.0, 100.0))
		self.assertEqual(power["share_percent"], 75.0)
		self.assertEqual(chart["data"]["labels"][0], "Power")

	def test_downtime_report_ignores_unsubmitted_runs_and_runs_outside_the_dates(self):
		self.make_run("D3", self.factory_a, downtime=[(self.power, "09:00:00", "10:00:00", 60)], submitted=False)
		self.make_run("D4", self.factory_a, downtime=[(self.power, "09:00:00", "10:00:00", 60)], shift_date="2026-11-01")
		_c, rows, *_ = css_downtime_analysis.execute(self.filters(css_organizational_unit=self.factory_a))
		self.assertEqual(rows, [])

	def test_downtime_report_with_no_data_is_empty_and_rejects_bad_dates(self):
		_c, rows, *_ = css_downtime_analysis.execute(self.filters(css_organizational_unit=self.factory_a))
		self.assertEqual(rows, [])
		with self.assertRaises(frappe.ValidationError):
			css_downtime_analysis.execute({"company": self.company, "from_date": "2026-12-31", "to_date": "2026-12-01"})
		with self.assertRaises(frappe.ValidationError):
			css_downtime_analysis.execute({"company": self.company})

	def test_downtime_reason_without_a_category_is_uncategorised(self):
		reason = frappe.get_doc({"doctype": "CSS Downtime Reason", "reason_name": f"RPT TEST NOCAT {self.suffix}", "category": "Power", "is_enabled": 1}).insert(ignore_permissions=True)
		# new records must choose a category; an older or imported record can still have none
		frappe.db.set_value("CSS Downtime Reason", reason.name, "category", None)
		self.make_run("D5", self.factory_a, downtime=[(reason.name, "09:00:00", "10:00:00", 60)])
		_c, rows, *_ = css_downtime_analysis.execute(self.filters(css_organizational_unit=self.factory_a))
		self.assertEqual(rows[0]["category"], "Uncategorised")
		self.created["CSS Downtime Reason"].append(reason.name)

	# run performance
	def test_run_performance_lists_runs_worst_oee_first_with_flag_text(self):
		low = self.make_run("P1", self.factory_a, downtime=[(self.power, "09:00:00", "12:00:00", 180)], good=200)
		high = self.make_run("P2", self.factory_a, good=470)
		flagged = self.make_run("P3", self.factory_a, flagged=True)
		_c, rows = css_run_performance.execute(self.filters(css_organizational_unit=self.factory_a))
		self.assertEqual({r["manufacturing_run"] for r in rows}, {low, high, flagged})
		oees = [r["oee_percent"] for r in rows if r["oee_percent"] is not None]
		self.assertEqual(oees, sorted(oees))
		self.assertEqual(rows[0]["manufacturing_run"], low)
		flagged_row = next(r for r in rows if r["manufacturing_run"] == flagged)
		self.assertGreaterEqual(flagged_row["integrity_flag_count"], 1)
		self.assertIn("ROUND_FIGURE", flagged_row["integrity_flags"])
		low_row = rows[0]
		self.assertEqual(low_row["downtime_hours"], 3.0)
		self.assertEqual(low_row["units_per_operator"], 50.0)

	def test_flagged_only_filter_on_the_report(self):
		self.make_run("P4", self.factory_a, good=380)
		flagged = self.make_run("P5", self.factory_a, flagged=True)
		_c, rows = css_run_performance.execute(self.filters(css_organizational_unit=self.factory_a, flagged_only=1))
		self.assertEqual([r["manufacturing_run"] for r in rows], [flagged])

	def test_run_without_downtime_has_zero_downtime_hours(self):
		run = self.make_run("P6", self.factory_a, good=380)
		_c, rows = css_run_performance.execute(self.filters(css_organizational_unit=self.factory_a))
		self.assertEqual(next(r for r in rows if r["manufacturing_run"] == run)["downtime_hours"], 0)

	# maintenance due
	def test_maintenance_due_report(self):
		today = getdate(nowdate())
		overdue = self.make_event(self.factory_a, "ASSET-RPT-1", meter_current=150, minutes_to_start=20, repair=60)
		soon = self.make_event(self.factory_a, "ASSET-RPT-2", meter_current=95)
		fine = self.make_event(self.factory_a, "ASSET-RPT-3", meter_current=10)
		dated = self.make_event(self.factory_a, "ASSET-RPT-4", next_service_date=add_days(today, 10))
		far = self.make_event(self.factory_a, "ASSET-RPT-5", next_service_date=add_days(today, 90))
		done = self.make_event(self.factory_a, "ASSET-RPT-6", meter_current=150, lifecycle="Completed")
		_c, rows = css_maintenance_due.execute({"company": self.company, "css_organizational_unit": self.factory_a, "due_within_days": 30})
		names = {r["maintenance_event"] for r in rows}
		self.assertEqual(names, {overdue, soon, dated})
		self.assertEqual(rows[0]["maintenance_event"], overdue)
		self.assertEqual(rows[0]["avg_minutes_to_start"], 20.0)
		self.assertEqual(rows[0]["total_repair_minutes"], 60.0)
		self.assertNotIn(fine, names)
		self.assertNotIn(far, names)
		self.assertNotIn(done, names)
		_c, wide = css_maintenance_due.execute({"company": self.company, "css_organizational_unit": self.factory_a, "due_within_days": 120})
		self.assertIn(far, {r["maintenance_event"] for r in wide})

	def test_maintenance_due_requires_a_company_and_a_sensible_window(self):
		with self.assertRaises(frappe.ValidationError):
			css_maintenance_due.execute({})
		with self.assertRaises(frappe.ValidationError):
			css_maintenance_due.execute({"company": self.company, "due_within_days": -1})

	# permissions
	def test_scoped_user_sees_only_their_own_units_rows(self):
		self.make_run("S1", self.factory_a, downtime=[(self.power, "09:00:00", "10:00:00", 60)], flagged=True)
		self.make_run("S2", self.factory_b, downtime=[(self.machine, "09:00:00", "11:00:00", 120)], flagged=True)
		self.make_event(self.factory_a, "ASSET-RPT-A", meter_current=150)
		self.make_event(self.factory_b, "ASSET-RPT-B", meter_current=150)
		roles = ["CSS Core Manager", "CSS Production Executor", "CSS Maintenance Planner"]
		user_a = self.make_user(self.factory_a, roles)
		frappe.set_user(user_a)
		try:
			# no unit filter: still only unit A
			_c, perf = css_run_performance.execute(self.filters())
			self.assertEqual({r["css_organizational_unit"] for r in perf}, {self.factory_a})
			_c, downtime, *_ = css_downtime_analysis.execute(self.filters())
			categories = {r["category"] for r in downtime if r["indent"] == 0 and r["category"] != "Total"}
			self.assertEqual(categories, {"Power"})
			_c, due = css_maintenance_due.execute({"company": self.company})
			self.assertEqual({r["css_organizational_unit"] for r in due}, {self.factory_a})
			# asking for the other unit explicitly returns nothing, not an error and not their rows
			_c, other = css_run_performance.execute(self.filters(css_organizational_unit=self.factory_b))
			self.assertEqual(other, [])
			_c, other_downtime, *_ = css_downtime_analysis.execute(self.filters(css_organizational_unit=self.factory_b))
			self.assertEqual(other_downtime, [])
			_c, other_due = css_maintenance_due.execute({"company": self.company, "css_organizational_unit": self.factory_b})
			self.assertEqual(other_due, [])
			# dashboard numbers are scoped the same way
			self.assertEqual(management.get_overdue_maintenance_count()["value"], 1)
		finally:
			frappe.set_user("Administrator")

	def test_administrator_sees_both_units(self):
		self.make_event(self.factory_a, "ASSET-RPT-A", meter_current=150)
		self.make_event(self.factory_b, "ASSET-RPT-B", meter_current=150)
		_c, due = css_maintenance_due.execute({"company": self.company})
		self.assertEqual({r["css_organizational_unit"] for r in due}, {self.factory_a, self.factory_b})

	# dashboard numbers
	def test_dashboard_numbers_cover_the_last_30_days_only(self):
		today = nowdate()
		self.make_run("N1", self.factory_a, downtime=[(self.power, "09:00:00", "10:00:00", 60)], flagged=True, shift_date=today)
		self.make_run("N2", self.factory_a, downtime=[(self.power, "09:00:00", "10:00:00", 60)], flagged=True, shift_date=str(add_days(today, -45)))
		before_flagged = management.get_flagged_runs_count()["value"]
		before_hours = management.get_downtime_hours_last_30_days()["value"]
		# the same call on a fresh site state: the two runs above add one flagged run and one hour
		self.make_run("N3", self.factory_a, downtime=[(self.power, "09:00:00", "10:30:00", 90)], flagged=True, shift_date=today)
		self.assertEqual(management.get_flagged_runs_count()["value"], before_flagged + 1)
		self.assertEqual(management.get_downtime_hours_last_30_days()["value"], before_hours + 1.5)

	def test_number_card_records_and_workspace_are_consistent(self):
		for label in ("Open Maintenance Overdue", "Flagged Runs Last 30 Days", "Downtime Hours Last 30 Days"):
			card = frappe.get_doc("Number Card", label)
			self.assertEqual(card.type, "Custom")
			self.assertTrue(frappe.get_attr(card.method))
		workspace = frappe.get_doc("Workspace", "CSS Operations")
		linked = {row.link_to for row in workspace.links if row.type == "Link"}
		for report in ("CSS Downtime Analysis", "CSS Maintenance Due", "CSS Run Performance"):
			self.assertIn(report, linked)
			self.assertTrue(frappe.db.exists("Report", report))
		self.assertEqual(len(frappe.parse_json(workspace.content)), len(set(b["id"] for b in frappe.parse_json(workspace.content))))


class TestOeeNeverCalculated(TestCase):
	"""The database stores 0 for a figure never calculated; only a known machine rate makes 0% real."""

	def test_run_without_rate_has_no_oee_and_sorts_last(self):
		from css_group_core.reports_kpi import run_performance_rows
		rows = run_performance_rows([
			{"name": "NOCALC", "oee_percent": 0, "ideal_rate_per_hour": 0},
			{"name": "REAL0", "oee_percent": 0, "ideal_rate_per_hour": 60},
			{"name": "GOOD", "oee_percent": 80, "ideal_rate_per_hour": 60},
		])
		self.assertEqual([r["manufacturing_run"] for r in rows], ["REAL0", "GOOD", "NOCALC"])
		self.assertIsNone(rows[2]["oee_percent"])
		self.assertEqual(rows[0]["oee_percent"], 0)

	def test_overview_average_counts_real_zero_but_not_uncalculated(self):
		import frappe

		from css_group_core.management import build_rows
		runs = [
			frappe._dict(name="A", planned_qty=1, actual_completed_qty=1, good_output_qty=1, damaged_output_qty=0, oee_percent=0, ideal_rate_per_hour=60),
			frappe._dict(name="B", planned_qty=1, actual_completed_qty=1, good_output_qty=1, damaged_output_qty=0, oee_percent=80, ideal_rate_per_hour=60),
			frappe._dict(name="C", planned_qty=1, actual_completed_qty=1, good_output_qty=1, damaged_output_qty=0, oee_percent=0, ideal_rate_per_hour=0),
		]
		perf = next(r for r in build_rows(runs, [], [], [], [], []) if r["metric"] == "Performance Summary")
		self.assertEqual((perf["total"], perf["average_oee_percent"]), (2, 40))
