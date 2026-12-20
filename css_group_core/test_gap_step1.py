from datetime import date, datetime
from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core.downtime_reasons import (
	DEFAULT_DOWNTIME_REASONS,
	default_reason_rows,
	ensure_downtime_reasons,
)
from css_group_core.install import merge_custom_fields
from css_group_core.manufacturing import build_reconciliation_exceptions
from css_group_core.operational_controls import calculate_repair_timeline
from css_group_core.operations import build_run_kpis
from css_group_core.tolerance import (
	is_within_tolerance,
	select_loss_tolerance,
	validate_tolerance_values,
)


class TestMergeCustomFields(TestCase):
	def test_lists_are_concatenated_not_replaced(self):
		merged = merge_custom_fields(
			{"Work Order": [{"fieldname": "css_organizational_unit"}], "BOM": [{"fieldname": "a"}]},
			{"Work Order": [{"fieldname": "css_production_plan"}]},
		)
		self.assertEqual(
			[f["fieldname"] for f in merged["Work Order"]],
			["css_organizational_unit", "css_production_plan"],
		)
		self.assertEqual(len(merged["BOM"]), 1)

	def test_duplicate_fieldname_is_rejected(self):
		with self.assertRaises(ValueError):
			merge_custom_fields({"BOM": [{"fieldname": "a"}]}, {"BOM": [{"fieldname": "a"}]})


class TestLossTolerance(TestCase):
	ROWS = (
		{"name": "T-CO", "css_organizational_unit": None, "item_code": None, "tolerance_percent": 2,
		 "valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)},
		{"name": "T-UNIT", "css_organizational_unit": "U1", "item_code": None, "tolerance_percent": 1.5,
		 "valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)},
		{"name": "T-ITEM", "css_organizational_unit": None, "item_code": "FEED", "tolerance_percent": 1,
		 "valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)},
		{"name": "T-BOTH", "css_organizational_unit": "U1", "item_code": "FEED", "tolerance_percent": 0.5,
		 "valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)},
	)

	def test_most_specific_wins(self):
		def pick(unit, item):
			return select_loss_tolerance(self.ROWS, unit, item, "2026-06-01")["name"]

		self.assertEqual(pick("U1", "FEED"), "T-BOTH")
		self.assertEqual(pick("U1", "OTHER"), "T-UNIT")
		self.assertEqual(pick("U2", "FEED"), "T-ITEM")
		self.assertEqual(pick("U2", "OTHER"), "T-CO")

	def test_none_when_out_of_dates_or_scope(self):
		self.assertIsNone(select_loss_tolerance(self.ROWS, "U1", "FEED", "2027-01-01"))
		self.assertIsNone(select_loss_tolerance([], "U1", "FEED", "2026-06-01"))

	def test_validity_boundaries_are_inclusive_and_datetimes_accepted(self):
		self.assertIsNotNone(select_loss_tolerance(self.ROWS, "U2", "X", datetime(2026, 12, 31, 23, 0)))
		self.assertIsNotNone(select_loss_tolerance(self.ROWS, "U2", "X", "2026-01-01"))

	def test_validation(self):
		validate_tolerance_values(0, "2026-01-01", "2026-01-01")
		validate_tolerance_values(100, "2026-01-01", "2026-12-31")
		for bad in (-0.1, 100.1, "abc", None):
			with self.assertRaises(ValueError):
				validate_tolerance_values(bad, "2026-01-01", "2026-12-31")
		with self.assertRaises(ValueError):
			validate_tolerance_values(1, "2026-12-31", "2026-01-01")
		with self.assertRaises(ValueError):
			validate_tolerance_values(1, None, "2026-01-01")

	def test_within_tolerance_boundary(self):
		self.assertTrue(is_within_tolerance(0.5, 0.5))
		self.assertTrue(is_within_tolerance(-0.4, 0.5))
		self.assertFalse(is_within_tolerance(0.51, 0.5))
		self.assertFalse(is_within_tolerance(None, 5))
		self.assertFalse(is_within_tolerance(1, None))


class TestReconciliationTolerance(TestCase):
	def summary(self, qty, percent):
		return {
			"good_output_variance_qty": 0,
			"unexplained_output_qty": qty,
			"unclassified_finished_qty": 0,
			"overclassified_finished_qty": 0,
			"unexplained_output_percent": percent,
			"finished_uom": "Kg",
		}

	def types(self, summary, tolerance):
		return [e["exception_type"] for e in build_reconciliation_exceptions([], summary, tolerance)]

	def test_without_tolerance_every_variance_is_reported(self):
		self.assertEqual(self.types(self.summary(0.01, 0.001), None), ["Unexplained Output Balance"])

	def test_within_tolerance_is_not_an_exception(self):
		self.assertEqual(self.types(self.summary(50, 0.5), 1), [])
		self.assertEqual(self.types(self.summary(-50, -0.5), 0.5), [])

	def test_above_tolerance_is_an_exception_with_clear_details(self):
		exceptions = build_reconciliation_exceptions([], self.summary(150, 1.5), 1)
		self.assertEqual(len(exceptions), 1)
		self.assertIn("1.50%", exceptions[0]["details"])
		self.assertIn("1.00%", exceptions[0]["details"])

	def test_undefined_percent_is_never_within_tolerance(self):
		self.assertEqual(self.types(self.summary(5, None), 100), ["Unexplained Output Balance"])

	def test_tolerance_does_not_hide_other_variances(self):
		summary = self.summary(0, 0)
		summary["good_output_variance_qty"] = 3
		self.assertEqual(self.types(summary, 100), ["Good Output Variance"])


class TestRepairTimeline(TestCase):
	def test_full_timeline(self):
		result = calculate_repair_timeline(
			datetime(2026, 12, 1, 8, 0), datetime(2026, 12, 1, 9, 30), datetime(2026, 12, 1, 13, 30)
		)
		self.assertEqual(result["minutes_to_start"], 90)
		self.assertEqual(result["total_repair_minutes"], 240)
		self.assertEqual(result["total_downtime_minutes"], 330)

	def test_partial_timeline_leaves_unknowns_empty(self):
		result = calculate_repair_timeline(datetime(2026, 12, 1, 8, 0), None, None)
		self.assertEqual(result, {"minutes_to_start": None, "total_repair_minutes": None, "total_downtime_minutes": None})

	def test_out_of_order_times_are_rejected(self):
		with self.assertRaises(ValueError):
			calculate_repair_timeline(datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 8), None)
		with self.assertRaises(ValueError):
			calculate_repair_timeline(datetime(2026, 12, 1, 9), None, datetime(2026, 12, 1, 8))
		with self.assertRaises(ValueError):
			calculate_repair_timeline(None, datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 8))

	def test_repair_with_instant_completion_is_zero_minutes(self):
		now = datetime(2026, 12, 1, 8)
		self.assertEqual(calculate_repair_timeline(now, now, now)["total_downtime_minutes"], 0)


class TestRunKpis(TestCase):
	START = datetime(2026, 12, 1, 8, 0)
	END = datetime(2026, 12, 1, 16, 0)

	def test_known_values(self):
		# 480 min window, 60 min stopped, rate 60/h = 1/min, 400 made, 380 good, 4 operators
		k = build_run_kpis(self.START, self.END, 60, 60, 400, 380, 4)
		self.assertAlmostEqual(k["availability_percent"], 87.5)
		self.assertAlmostEqual(k["performance_percent"], 400 / 420 * 100)
		self.assertAlmostEqual(k["quality_percent"], 95)
		self.assertAlmostEqual(k["oee_percent"], 0.875 * (400 / 420) * 0.95 * 100)
		self.assertEqual(k["units_per_operator"], 100)
		self.assertEqual(k["units_per_operator_hour"], 12.5)
		self.assertEqual(k["note"], "")

	def test_no_capacity_profile_skips_oee_but_keeps_productivity(self):
		k = build_run_kpis(self.START, self.END, 0, None, 400, 380, 4)
		self.assertIsNone(k["oee_percent"])
		self.assertEqual(k["units_per_operator"], 100)
		self.assertIn("No approved capacity profile", k["note"])

	def test_no_time_window_returns_note_only(self):
		k = build_run_kpis(None, None, 0, 60, 400, 380, 4)
		self.assertIsNone(k["oee_percent"])
		self.assertIn("No Job Card time window", k["note"])

	def test_zero_or_negative_window_is_handled(self):
		self.assertIn("empty", build_run_kpis(self.START, self.START, 0, 60, 1, 1, 1)["note"])
		self.assertIn("empty", build_run_kpis(self.END, self.START, 0, 60, 1, 1, 1)["note"])

	def test_good_above_actual_never_raises(self):
		k = build_run_kpis(self.START, self.END, 0, 60, 100, 120, 2)
		self.assertIsNone(k["oee_percent"])
		self.assertIn("OEE not calculated", k["note"])

	def test_downtime_longer_than_window_never_raises(self):
		k = build_run_kpis(self.START, self.END, 600, 60, 100, 100, 2)
		self.assertIsNone(k["oee_percent"])

	def test_performance_over_100_is_noted(self):
		k = build_run_kpis(self.START, self.END, 0, 10, 4000, 4000, 2)
		self.assertIn("above 100%", k["note"])

	def test_no_operators_skips_productivity(self):
		k = build_run_kpis(self.START, self.END, 0, 60, 400, 400, 0)
		self.assertIsNone(k["units_per_operator"])
		self.assertIsNotNone(k["oee_percent"])


class TestDowntimeReasonCatalog(TestCase):
	def test_catalog_matches_the_meeting_categories(self):
		self.assertEqual(
			set(DEFAULT_DOWNTIME_REASONS),
			{"Power", "Machine", "Raw Material", "Workforce", "Safety", "Quality", "Operations", "External"},
		)
		names = [row["reason_name"] for row in default_reason_rows()]
		self.assertEqual(len(names), len(set(names)))
		self.assertIn("Power: Grid outage", names)


class TestStep1Database(FrappeTestCase):
	def test_seeding_is_idempotent_and_never_overwrites(self):
		ensure_downtime_reasons()
		frappe.db.set_value("CSS Downtime Reason", "Power: Grid outage", "is_enabled", 0)
		self.assertEqual(ensure_downtime_reasons(), 0)
		self.assertEqual(frappe.db.get_value("CSS Downtime Reason", "Power: Grid outage", "is_enabled"), 0)
		frappe.db.set_value("CSS Downtime Reason", "Power: Grid outage", "is_enabled", 1)

	def test_unit_field_exists_on_every_scoped_doctype_that_needs_it(self):
		for doctype in ("Production Plan", "Work Order", "Quality Action", "Quality Inspection"):
			self.assertTrue(frappe.get_meta(doctype).has_field("css_organizational_unit"), doctype)

	def test_run_performance_uses_approved_profile_and_never_blocks(self):
		run = frappe.new_doc("CSS Manufacturing Run")
		run.actual_start = "2026-12-01 08:00:00"
		run.actual_end = "2026-12-01 16:00:00"
		run.total_downtime_minutes = 60
		run.actual_completed_qty = 400
		run.good_output_qty = 380
		run.actual_operator_count = 4
		with patch.object(type(run), "get_validated_rate_per_hour", return_value=60):
			run.set_performance()
		self.assertAlmostEqual(run.availability_percent, 87.5)
		self.assertEqual(run.kpi_note, "")
		with patch.object(type(run), "get_validated_rate_per_hour", return_value=None):
			run.set_performance()
		self.assertIsNone(run.oee_percent)
		self.assertIn("No approved capacity profile", run.kpi_note)

	def test_maintenance_event_derives_timeline_and_requires_breakdown_fields(self):
		event = frappe.new_doc("CSS Maintenance Event")
		event.event_type = "Breakdown"
		event.broke_down_at = "2026-12-01 08:00:00"
		event.started_at = "2026-12-01 09:00:00"
		event.completed_at = "2026-12-01 11:00:00"
		event.set_repair_timeline()
		self.assertEqual(event.minutes_to_start, 60)
		self.assertEqual(event.total_repair_minutes, 120)
		self.assertEqual(event.total_downtime_minutes, 180)

		event.docstatus = 1
		event.work_performed = "Replaced bearing"
		event.source_evidence = "/files/report.pdf"
		event.repair_category = None
		with self.assertRaises(frappe.ValidationError):
			event.validate_completion()
		event.repair_category = "Mechanical"
		event.validate_completion()

		event.started_at = "2026-12-01 07:00:00"
		with self.assertRaises(frappe.ValidationError):
			event.set_repair_timeline()

	def test_preventive_event_does_not_need_breakdown_time(self):
		event = frappe.new_doc("CSS Maintenance Event")
		event.event_type = "Preventive"
		event.docstatus = 1
		event.work_performed = "Greased"
		event.source_evidence = "/files/x.pdf"
		event.validate_completion()

	def test_loss_tolerance_rules(self):
		company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		self.assertTrue(company, "The CSS Group Company must exist on the test site.")

		def make(percent=1, start="2026-01-01", end="2026-12-31", **extra):
			return frappe.get_doc(
				{
					"doctype": "CSS Loss Tolerance",
					"company": company,
					"tolerance_percent": percent,
					"valid_from": start,
					"valid_to": end,
					"approved_by": "Administrator",
					"source_evidence": "/files/approval.pdf",
					"is_active": 1,
					**extra,
				}
			)

		with self.assertRaises(frappe.ValidationError):
			make(percent=101).insert()
		with self.assertRaises(frappe.ValidationError):
			make(start="2026-12-31", end="2026-01-01").insert()

		first = make(percent=1.25)
		first.insert()
		first.submit()
		from css_group_core.tolerance import get_applicable_loss_tolerance

		found = get_applicable_loss_tolerance(company, None, "ANY-ITEM", "2026-06-01")
		self.assertEqual(found.name, first.name)
		self.assertEqual(found.tolerance_percent, 1.25)
		self.assertIsNone(get_applicable_loss_tolerance(company, None, "ANY-ITEM", "2027-06-01"))

		with self.assertRaises(frappe.ValidationError):
			make(percent=2, start="2026-06-01", end="2027-06-01").insert()

	def test_run_downtime_requires_an_enabled_reason(self):
		ensure_downtime_reasons()

		def run_with(cause):
			run = frappe.new_doc("CSS Manufacturing Run")
			run.actual_start = "2026-12-01 08:00:00"
			run.actual_end = "2026-12-01 16:00:00"
			run.append(
				"downtime_events",
				{"cause": cause, "from_time": "2026-12-01 09:00:00", "to_time": "2026-12-01 10:30:00"},
			)
			return run

		run = run_with("Power: Grid outage")
		run.validate_downtime()
		self.assertEqual(run.total_downtime_minutes, 90)

		with self.assertRaises(frappe.ValidationError):
			run_with("").validate_downtime()

		frappe.db.set_value("CSS Downtime Reason", "Power: Grid outage", "is_enabled", 0)
		try:
			with self.assertRaises(frappe.ValidationError):
				run_with("Power: Grid outage").validate_downtime()
		finally:
			frappe.db.set_value("CSS Downtime Reason", "Power: Grid outage", "is_enabled", 1)

	def test_overlapping_downtime_with_reasons_is_still_rejected(self):
		ensure_downtime_reasons()
		run = frappe.new_doc("CSS Manufacturing Run")
		run.actual_start = "2026-12-01 08:00:00"
		run.actual_end = "2026-12-01 16:00:00"
		for start, end in (("09:00", "10:00"), ("09:30", "11:00")):
			run.append(
				"downtime_events",
				{"cause": "Machine: Mechanical fault", "from_time": f"2026-12-01 {start}:00", "to_time": f"2026-12-01 {end}:00"},
			)
		with self.assertRaises(frappe.ValidationError):
			run.validate_downtime()

