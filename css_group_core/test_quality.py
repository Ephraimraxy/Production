from datetime import date
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import frappe
from css_group_core.food_safety import evaluate_food_safety_measurement
from css_group_core.quality import (
	get_active_quality_specification,
	get_all_permitted_rows,
	validate_delivery_note_quality_release,
	validate_purchase_receipt_quality_release,
	validate_quality_inspection_source,
	validate_stock_entry_quality_release,
)
from css_group_core.css_group_core.report.css_quality_overview.css_quality_overview import (
	build_rows,
	execute as execute_quality_overview,
)


class TestFoodSafetyMeasurement(TestCase):
	def test_numerical_limits_are_inclusive_and_support_one_sided_ranges(self):
		self.assertTrue(evaluate_food_safety_measurement(5, 5, 10))
		self.assertTrue(evaluate_food_safety_measurement(10, 5, 10))
		self.assertTrue(evaluate_food_safety_measurement(-5, -10, None))
		self.assertTrue(evaluate_food_safety_measurement(5, None, 10))
		self.assertFalse(evaluate_food_safety_measurement(4.99, 5, 10))
		self.assertFalse(evaluate_food_safety_measurement(10.01, 5, 10))

	def test_numerical_limits_reject_missing_invalid_and_non_finite_values(self):
		for value, minimum, maximum in (
			(None, 0, 10),
			("not-a-number", 0, 10),
			(float("nan"), 0, 10),
			(5, None, None),
			(5, 10, 0),
		):
			with self.subTest(value=value, minimum=minimum, maximum=maximum):
				with self.assertRaises(ValueError):
					evaluate_food_safety_measurement(value, minimum, maximum)


class TestActiveQualitySpecification(TestCase):
	def setUp(self):
		self.stage = SimpleNamespace(inspection_type="Incoming", is_required=1)
		self.specification = SimpleNamespace(
			inspection_stages=[self.stage],
			check_permission=lambda permission: None,
		)

	@patch("css_group_core.quality.frappe.get_doc")
	@patch("css_group_core.quality.frappe.get_list")
	def test_returns_only_active_specification_for_the_same_organizational_unit(
		self, get_list, get_doc
	):
		get_list.return_value = [
			SimpleNamespace(name="QS-1", css_organizational_unit="UNIT-A")
		]
		get_doc.return_value = self.specification

		result = get_active_quality_specification(
			"ITEM-1", "Incoming", "COMPANY", "UNIT-A", date(2026, 12, 19)
		)

		self.assertEqual(result, (self.specification, self.stage))
		self.assertEqual(get_list.call_args.kwargs["filters"]["docstatus"], 1)

	@patch("css_group_core.quality.frappe.get_list")
	def test_permitted_row_queries_continue_past_a_full_page(self, get_list):
		get_list.side_effect = [
			[SimpleNamespace(name=f"ROW-{index}") for index in range(1000)],
			[SimpleNamespace(name="ROW-LAST")],
		]

		rows = get_all_permitted_rows("CSS Quality Specification", {}, ["name"])

		self.assertEqual(len(rows), 1001)
		self.assertEqual(get_list.call_args_list[1].kwargs["start"], 1000)

	@patch("css_group_core.quality.frappe.get_doc")
	@patch("css_group_core.quality.frappe.get_list")
	def test_does_not_silently_use_a_specification_from_another_unit(self, get_list, get_doc):
		get_list.return_value = [
			SimpleNamespace(name="QS-1", css_organizational_unit="UNIT-B")
		]
		get_doc.return_value = self.specification

		with self.assertRaises(frappe.ValidationError):
			get_active_quality_specification(
				"ITEM-1", "Incoming", "COMPANY", "UNIT-A", date(2026, 12, 19)
			)

	@patch("css_group_core.quality.frappe.get_doc")
	@patch("css_group_core.quality.frappe.get_list")
	def test_rejects_overlapping_active_specs_in_the_same_unit(self, get_list, get_doc):
		get_list.return_value = [
			SimpleNamespace(name="QS-1", css_organizational_unit="UNIT-A"),
			SimpleNamespace(name="QS-2", css_organizational_unit="UNIT-A"),
		]
		get_doc.return_value = self.specification

		with self.assertRaises(frappe.ValidationError):
			get_active_quality_specification(
				"ITEM-1", "Incoming", "COMPANY", "UNIT-A", date(2026, 12, 19)
			)


class TestQualityInspectionSource(TestCase):
	@patch("css_group_core.quality.frappe.get_doc")
	def test_job_card_must_match_inspection_company_unit_and_item(self, get_doc):
		source = frappe._dict(
			{
				"company": "COMPANY",
				"css_organizational_unit": "UNIT-B",
				"production_item": "ITEM-1",
				"check_permission": lambda permission: None,
			}
		)
		get_doc.return_value = source
		doc = frappe._dict(
			{
				"reference_type": "Job Card",
				"reference_name": "JC-1",
				"company": "COMPANY",
				"css_organizational_unit": "UNIT-A",
				"item_code": "ITEM-1",
				"batch_no": None,
			}
		)

		with self.assertRaises(frappe.ValidationError):
			validate_quality_inspection_source(doc)

	@patch("css_group_core.quality.frappe.db.get_value", return_value="UNIT-A")
	@patch("css_group_core.quality.frappe.get_doc")
	def test_finished_inspection_can_link_to_matching_delivery_note_row(
		self, get_doc, get_value
	):
		row = frappe._dict(
			{
				"name": "DNI-1",
				"item_code": "ITEM-1",
				"batch_no": "BATCH-1",
				"warehouse": "FINISHED - CSS",
			}
		)
		source = frappe._dict(
			{
				"company": "COMPANY",
				"items": [row],
				"check_permission": lambda permission: None,
			}
		)
		get_doc.return_value = source
		doc = frappe._dict(
			{
				"reference_type": "Delivery Note",
				"reference_name": "DN-1",
				"child_row_reference": "DNI-1",
				"company": "COMPANY",
				"css_organizational_unit": "UNIT-A",
				"item_code": "ITEM-1",
				"batch_no": "BATCH-1",
			}
		)

		validate_quality_inspection_source(doc, item_has_batch_no=True)

		get_value.assert_called_once_with("Warehouse", "FINISHED - CSS", "css_organizational_unit")


class TestStockEntryQualityBoundary(TestCase):
	@patch("css_group_core.quality._require_batch_release")
	@patch("css_group_core.quality._batch_numbers_from_row")
	def test_manufacture_receipt_checks_finished_release_only(
		self, batch_numbers, require_release
	):
		batch_numbers.return_value = ["FG-BATCH-1"]
		row = frappe._dict(
			item_code="FG-1",
			t_warehouse="Finished Goods",
			s_warehouse=None,
			is_finished_item=1,
			serial_and_batch_bundle=None,
			batch_no="FG-BATCH-1",
		)
		doc = SimpleNamespace(
			purpose="Manufacture",
			posting_date=date(2026, 12, 21),
			company="COMPANY",
			css_organizational_unit="UNIT-A",
			items=[row],
		)

		validate_stock_entry_quality_release(doc)

		require_release.assert_called_once_with(
			"FG-1",
			"FG-BATCH-1",
			"Finished Product",
			"COMPANY",
			"UNIT-A",
			date(2026, 12, 21),
		)

	@patch("css_group_core.quality._require_batch_release")
	@patch("css_group_core.quality._batch_numbers_from_row")
	def test_material_consumption_checks_incoming_release(
		self, batch_numbers, require_release
	):
		batch_numbers.return_value = ["RAW-BATCH-1"]
		row = frappe._dict(
			item_code="RAW-1",
			t_warehouse=None,
			s_warehouse="Raw Materials",
			is_finished_item=0,
			serial_and_batch_bundle=None,
			batch_no="RAW-BATCH-1",
		)
		doc = SimpleNamespace(
			purpose="Material Consumption for Manufacture",
			posting_date=date(2026, 12, 21),
			company="COMPANY",
			css_organizational_unit="UNIT-A",
			items=[row],
		)

		validate_stock_entry_quality_release(doc)

		require_release.assert_called_once_with(
			"RAW-1",
			"RAW-BATCH-1",
			"Incoming",
			"COMPANY",
			"UNIT-A",
			date(2026, 12, 21),
		)


class TestStockReleaseDocumentBoundaries(TestCase):
	@patch("css_group_core.quality._require_batch_release")
	@patch("css_group_core.quality._batch_numbers_from_row")
	def test_purchase_receipt_checks_incoming_batch_release(
		self, batch_numbers, require_release
	):
		batch_numbers.return_value = ["RAW-BATCH-1"]
		doc = SimpleNamespace(
			posting_date=date(2026, 12, 21),
			company="COMPANY",
			css_organizational_unit="UNIT-A",
			items=[frappe._dict(item_code="RAW-1")],
		)

		validate_purchase_receipt_quality_release(doc)

		require_release.assert_called_once_with(
			"RAW-1",
			"RAW-BATCH-1",
			"Incoming",
			"COMPANY",
			"UNIT-A",
			date(2026, 12, 21),
		)

	@patch("css_group_core.quality.frappe.db.get_value", return_value="UNIT-A")
	@patch("css_group_core.quality._require_batch_release")
	@patch("css_group_core.quality._batch_numbers_from_row")
	def test_delivery_note_resolves_unit_from_warehouse_when_document_unit_is_missing(
		self, batch_numbers, require_release, get_value
	):
		batch_numbers.return_value = ["FG-BATCH-1"]
		doc = SimpleNamespace(
			posting_date=date(2026, 12, 21),
			company="COMPANY",
			items=[frappe._dict(item_code="FG-1", warehouse="Finished Goods")],
			get=lambda key, default=None: getattr(doc, key, default),
		)

		validate_delivery_note_quality_release(doc)

		get_value.assert_called_once_with(
			"Warehouse", "Finished Goods", "css_organizational_unit"
		)
		require_release.assert_called_once_with(
			"FG-1",
			"FG-BATCH-1",
			"Finished Product",
			"COMPANY",
			"UNIT-A",
			date(2026, 12, 21),
		)

	@patch("css_group_core.quality.frappe.db.get_value")
	@patch("css_group_core.quality._require_batch_release")
	@patch("css_group_core.quality._batch_numbers_from_row")
	def test_delivery_note_uses_document_unit_without_warehouse_lookup(
		self, batch_numbers, require_release, get_value
	):
		batch_numbers.return_value = ["FG-BATCH-1"]
		doc = SimpleNamespace(
			posting_date=date(2026, 12, 21),
			company="COMPANY",
			css_organizational_unit="UNIT-A",
			items=[frappe._dict(item_code="FG-1", warehouse="Finished Goods")],
			get=lambda key, default=None: getattr(doc, key, default),
		)

		validate_delivery_note_quality_release(doc)

		get_value.assert_not_called()
		require_release.assert_called_once_with(
			"FG-1",
			"FG-BATCH-1",
			"Finished Product",
			"COMPANY",
			"UNIT-A",
			date(2026, 12, 21),
		)


class TestQualityOverviewRows(TestCase):
	@patch("css_group_core.css_group_core.report.css_quality_overview.css_quality_overview.frappe.get_list")
	def test_report_scopes_queries_to_company_and_returns_empty_period_summaries(self, get_list):
		get_list.return_value = []

		columns, rows = execute_quality_overview(
			{"company": "COMPANY", "from_date": "2026-12-01", "to_date": "2026-12-31"}
		)

		self.assertEqual(len(columns), 9)
		self.assertEqual(len(rows), 6)
		self.assertTrue(all(row["total"] == 0 for row in rows if row["metric"] == "Inspection Summary"))
		self.assertEqual(get_list.call_args_list[1].kwargs["filters"]["company"], "COMPANY")

	def test_rejection_rate_uses_submitted_inspections_and_exposes_evidence_links(self):
		rows = build_rows(
			[
				SimpleNamespace(inspection_type="Incoming", status="Accepted", name="QI-1"),
				SimpleNamespace(inspection_type="Incoming", status="Rejected", name="QI-2"),
			],
			[
				SimpleNamespace(name="FSM-1", quality_action=None, batch_no="BATCH-1"),
			],
			[
				SimpleNamespace(
					name="DISP-1",
					batch_no="BATCH-1",
					inspection_type="Incoming",
					disposition="Hold",
				)
			],
			[SimpleNamespace(name="QA-1")],
			[SimpleNamespace(name="FSM-1", quality_action=None, batch_no="BATCH-1")],
		)

		incoming = next(
			row for row in rows if row["metric"] == "Inspection Summary" and row["stage"] == "Incoming"
		)
		self.assertEqual(incoming["total"], 2)
		self.assertEqual(incoming["exceptions"], 1)
		self.assertEqual(incoming["rate"], 50)
		self.assertIn(
			"QI-2",
			[
				row.get("quality_inspection")
				for row in rows
				if row["metric"] == "Rejected Inspection"
			],
		)
		self.assertIn(
			"FSM-1",
			[
				row.get("food_safety_monitoring")
				for row in rows
				if row["metric"] == "Food Safety Deviation"
			],
		)
