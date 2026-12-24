from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import frappe
from css_group_core.css_group_core.doctype.css_production_shift_pattern.css_production_shift_pattern import (
	calculate_shift_hours,
)
from css_group_core.planning import (
	allocate_shift_quantities,
	build_period_targets,
	calculate_material_capacity,
	calculate_shift_capacity,
)
from css_group_core.manufacturing import (
	build_reconciliation_exceptions,
	calculate_theoretical_output,
	reconcile_materials,
	reconcile_outputs,
)
from css_group_core.operations import (
	calculate_oee,
	calculate_next_maintenance,
	calculate_operator_productivity,
	calculate_production_flags,
	validate_safety_checklist,
)
from css_group_core.operational_controls import (
	calculate_repair_duration,
	calculate_inventory_replenishment,
	calculate_inventory_turnover,
	calculate_workforce_performance,
	build_management_exception_summary,
	calculate_energy_cost,
	calculate_operating_cost,
	evaluate_quality_result,
	evaluate_safety_incident,
)
from css_group_core.permissions import inherit_operational_unit
from css_group_core.css_group_core.doctype.css_production_routing_approval.css_production_routing_approval import (
	CSSProductionRoutingApproval,
)
from css_group_core.routing import (
	validate_job_card_routing,
	validate_routing_not_approved,
	validate_work_order_routing,
)


class TestCSSPlanningCalculations(TestCase):
	def test_shift_capacity_is_limited_by_machine_and_staffing(self):
		result = calculate_shift_capacity(
			shift_hours=8,
			machine_rate_per_hour=100,
			machine_availability_percent=75,
			operator_rate_per_hour=40,
			available_operators=10,
		)

		self.assertEqual(result["machine_capacity_qty"], 600)
		self.assertEqual(result["workforce_capacity_qty"], 3200)
		self.assertEqual(result["effective_capacity_qty"], 600)

		result = calculate_shift_capacity(8, 100, 100, 40, 2)
		self.assertEqual(result["effective_capacity_qty"], 640)

	def test_target_allocates_by_capacity_and_reports_unmet_target(self):
		result = allocate_shift_quantities(150, [100, 50, 0])

		self.assertEqual(result["shift_targets"], [100, 50, 0])
		self.assertEqual(result["shift_quantities"], [100, 50, 0])
		self.assertEqual(result["shortfall_qty"], 0)

		constrained = allocate_shift_quantities(300, [100, 50])
		self.assertEqual(constrained["shift_quantities"], [100, 50])
		self.assertEqual(constrained["shift_targets"], [200, 100])
		self.assertEqual(constrained["shortfall_qty"], 150)
		self.assertEqual(sum(constrained["shift_targets"]), 300)

		fractional = allocate_shift_quantities(1, [1, 1, 1])
		self.assertAlmostEqual(sum(fractional["shift_targets"]), 1)
		self.assertAlmostEqual(sum(fractional["shift_quantities"]), 1)

		small_quantities = allocate_shift_quantities(0.0000002, [0.0000001, 0.0000001])
		self.assertEqual(small_quantities["shift_quantities"], [0.0000001, 0.0000001])

	def test_material_availability_caps_production(self):
		result = calculate_material_capacity(
			100,
			[
				{
					"item_code": "RM-A",
					"stock_uom": "Kg",
					"required_per_unit": 2,
					"available_qty": 120,
				},
				{
					"item_code": "RM-B",
					"stock_uom": "Kg",
					"required_per_unit": 1,
					"available_qty": 70,
				},
			],
		)

		self.assertEqual(result["feasible_qty"], 60)
		self.assertEqual(result["materials"][0]["shortage_qty"], 80)
		self.assertEqual(result["materials"][1]["shortage_qty"], 30)

	def test_duplicate_bom_material_rows_share_the_same_available_stock(self):
		result = calculate_material_capacity(
			10,
			[
				{
					"item_code": "RM-A",
					"stock_uom": "Kg",
					"required_per_unit": 2,
					"available_qty": 12,
				},
				{
					"item_code": "RM-A",
					"stock_uom": "Kg",
					"required_per_unit": 1,
					"available_qty": 12,
				},
			],
		)

		self.assertEqual(result["feasible_qty"], 4)
		self.assertEqual(len(result["materials"]), 1)
		self.assertEqual(result["materials"][0]["required_per_unit"], 3)

	def test_period_rollups_reconcile_shift_targets_and_planned_quantities(self):
		rows = build_period_targets(
			[
				{
					"shift_date": date(2026, 12, 31),
					"shift_name": "DAY",
					"target_qty": 20,
					"planned_qty": 15,
					"period_start": date(2026, 12, 31),
					"period_end": date(2026, 12, 31),
				},
				{
					"shift_date": date(2027, 1, 1),
					"shift_name": "NIGHT",
					"target_qty": 30,
					"planned_qty": 25,
					"period_start": date(2027, 1, 1),
					"period_end": date(2027, 1, 1),
				},
			],
			annual_target_qty=50,
		)
		annual = rows[0]
		weekly = [row for row in rows if row["period_type"] == "Weekly"]
		self.assertEqual(annual["target_qty"], 50)
		self.assertEqual(annual["planned_qty"], 40)
		self.assertEqual(sum(row["target_qty"] for row in weekly), 50)
		self.assertEqual(sum(row["planned_qty"] for row in weekly), 40)
		self.assertEqual(len([row for row in rows if row["period_type"] == "Monthly"]), 2)

	def test_shift_hours_support_overnight_shifts_and_reject_invalid_breaks(self):
		self.assertEqual(calculate_shift_hours("22:00:00", "06:00:00", 30), 7.5)
		with self.assertRaises(ValueError):
			calculate_shift_hours("08:00:00", "09:00:00", 60)
		with self.assertRaises(ValueError):
			calculate_shift_hours("08:00:00", "09:00:00", -1)
		with self.assertRaises(ValueError):
			calculate_shift_hours("08:00:00", "09:00:00", float("nan"))

	def test_negative_capacity_and_zero_material_rates_fail_explicitly(self):
		with self.assertRaises(ValueError):
			calculate_shift_capacity(8, -1, 100, 40, 2)
		with self.assertRaises(ValueError):
			calculate_shift_capacity(float("nan"), 1, 100, 1, 1)
		with self.assertRaises(ValueError):
			calculate_material_capacity(
				1,
				[{"item_code": "RM-A", "stock_uom": "Kg", "required_per_unit": 0, "available_qty": 1}],
			)


class TestCSSManufacturingReconciliation(TestCase):
	def test_material_reconciliation_separates_transfer_consumption_returns_and_wip(self):
		rows = reconcile_materials(
			[{"item_code": "RM-A", "stock_uom": "Kg", "expected_qty": 75}],
			[
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Transfer", "qty": 80},
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Transfer Return", "qty": 5},
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Consumption", "qty": 73},
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Consumption Return", "qty": 1},
			],
		)

		self.assertEqual(
			(
				rows[0]["expected_qty"],
				rows[0]["net_transferred_qty"],
				rows[0]["net_consumed_qty"],
				rows[0]["wip_balance_qty"],
			),
			(75, 75, 72, 3),
		)
		self.assertEqual(rows[0]["usage_variance_qty"], -3)

	def test_material_reconciliation_flags_returns_greater_than_issues(self):
		row = reconcile_materials(
			[],
			[
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Transfer", "qty": 2},
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Transfer Return", "qty": 3},
			],
		)[0]
		exceptions = build_reconciliation_exceptions(
			[row],
			{
				"good_output_variance_qty": 0,
				"unexplained_output_qty": 0,
				"unclassified_finished_qty": 0,
				"overclassified_finished_qty": 0,
			},
		)

		self.assertEqual(row["net_transferred_qty"], -1)
		self.assertEqual(
			{item["exception_type"] for item in exceptions},
			{
				"Material Transfer Variance",
				"Transfer Return Exceeds Transfer",
				"Negative WIP Balance",
			},
		)

	def test_material_reconciliation_flags_nonzero_transfer_and_usage_variance(self):
		rows = reconcile_materials(
			[{"item_code": "RM-A", "stock_uom": "Kg", "expected_qty": 10}],
			[
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Transfer", "qty": 8},
				{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Consumption", "qty": 8},
			],
		)
		exceptions = build_reconciliation_exceptions(
			rows,
			{
				"good_output_variance_qty": 0,
				"unexplained_output_qty": 0,
				"unclassified_finished_qty": 0,
				"overclassified_finished_qty": 0,
			},
		)

		self.assertEqual(rows[0]["transfer_variance_qty"], -2)
		self.assertEqual(rows[0]["usage_variance_qty"], -2)
		self.assertEqual(
			[item["exception_type"] for item in exceptions],
			["Material Transfer Variance", "Material Usage Variance"],
		)

	def test_theoretical_output_uses_the_limiting_bom_material(self):
		result = calculate_theoretical_output(
			[
				{"item_code": "RM-A", "stock_uom": "Kg", "required_per_unit": 2},
				{"item_code": "RM-B", "stock_uom": "Kg", "required_per_unit": 1},
			],
			[
				{"item_code": "RM-A", "stock_uom": "Kg", "net_consumed_qty": 20},
				{"item_code": "RM-B", "stock_uom": "Kg", "net_consumed_qty": 3},
				{"item_code": "RM-B", "stock_uom": "Kg", "net_consumed_qty": 4},
			],
		)

		self.assertEqual(result, 7)

	def test_output_accounting_includes_byproducts_when_uom_matches(self):
		result = reconcile_outputs(
			planned_qty=10,
			production_item="FG-A",
			finished_uom="Kg",
			native_finished_qty=8,
			output_rows=[
				{"item_code": "FG-A", "stock_uom": "Kg", "output_category": "Good", "qty": 7},
				{"item_code": "FG-A", "stock_uom": "Kg", "output_category": "Damaged", "qty": 1},
				{
					"item_code": "BY-A",
					"stock_uom": "Kg",
					"output_category": "Recoverable By-product",
					"qty": 1,
				},
			],
			theoretical_output_qty=10,
		)

		self.assertEqual(result["accounted_output_qty"], 9)
		self.assertEqual(result["unexplained_output_qty"], 1)
		self.assertEqual(result["unexplained_output_percent"], 10)

	def test_output_accounting_flags_incompatible_byproduct_uom(self):
		result = reconcile_outputs(
			planned_qty=10,
			production_item="FG-A",
			finished_uom="Each",
			native_finished_qty=9,
			output_rows=[
				{
					"item_code": "FG-A",
					"stock_uom": "Each",
					"output_category": "Good",
					"qty": 8,
				},
				{
					"item_code": "FG-A",
					"stock_uom": "Each",
					"output_category": "Damaged",
					"qty": 1,
				},
				{
					"item_code": "BY-A",
					"stock_uom": "Kg",
					"output_category": "Recoverable By-product",
					"qty": 3,
				},
			],
		)

		self.assertEqual(result["good_output_variance_qty"], -2)
		self.assertEqual(result["unexplained_output_qty"], 1)
		self.assertEqual(result["unclassified_finished_qty"], 0)
		self.assertEqual(len(result["incompatible_uom_rows"]), 1)
		result["finished_uom"] = "Each"
		exceptions = build_reconciliation_exceptions([], result)
		self.assertEqual(
			{item["exception_type"] for item in exceptions},
			{
				"Good Output Variance",
				"Output UOM Requires Approved Conversion",
				"Unexplained Output Balance",
			},
		)

	def test_manual_waste_does_not_change_stock_traced_finished_balance(self):
		result = reconcile_outputs(
			planned_qty=10,
			production_item="FG-A",
			finished_uom="Each",
			native_finished_qty=9,
			output_rows=[
				{
					"item_code": "FG-A",
					"stock_uom": "Each",
					"output_category": "Good",
					"qty": 9,
				},
				{
					"item_code": "FG-A",
					"stock_uom": "Each",
					"output_category": "Waste",
					"qty": 2,
					"is_stock_traced": False,
				},
			],
		)

		self.assertEqual(result["accounted_output_qty"], 11)
		self.assertEqual(result["unclassified_finished_qty"], 0)
		self.assertEqual(result["overclassified_finished_qty"], 0)
		self.assertEqual(result["unexplained_output_qty"], -1)

	def test_reconciliation_rejects_negative_or_non_finite_quantities(self):
		with self.assertRaises(ValueError):
			reconcile_materials(
				[],
				[{"item_code": "RM-A", "stock_uom": "Kg", "movement_type": "Transfer", "qty": -1}],
			)
		with self.assertRaises(ValueError):
			reconcile_outputs(1, "FG-A", "Each", 0, [{"item_code": "FG-A", "stock_uom": "Each", "output_category": "Good", "qty": float("nan")}])

	def test_reconciliation_exceptions_have_no_implicit_tolerance(self):
		exceptions = build_reconciliation_exceptions(
			[
				{
					"item_code": "RM-A",
					"stock_uom": "Kg",
					"expected_qty": 10,
					"net_consumed_qty": 10.000001,
					"wip_balance_qty": -0.000001,
					"usage_variance_qty": 0.000001,
				}
			],
			{
				"good_output_variance_qty": 0,
				"unexplained_output_qty": 0,
				"unclassified_finished_qty": 0,
				"overclassified_finished_qty": 0,
				"finished_uom": "Each",
			},
		)

		self.assertEqual(
			[item["exception_type"] for item in exceptions],
			["Material Usage Variance", "Negative WIP Balance"],
		)


class TestCSSOperationalCalculations(TestCase):
	def test_energy_cost_calculates_total_and_unit_efficiency(self):
		result = calculate_energy_cost(
			kwh_consumed=500,
			tariff_per_kwh=100,
			good_output=1000,
			operating_hours=8,
		)
		self.assertEqual(result["total_energy_cost"], 50000)
		self.assertEqual(result["cost_per_output_unit"], 50)
		self.assertEqual(result["kwh_per_output_unit"], 0.5)
		self.assertEqual(result["kwh_per_operating_hour"], 62.5)

	def test_operating_cost_breakdown_and_unit_cost(self):
		result = calculate_operating_cost(
			material_cost=100000,
			labour_cost=25000,
			energy_cost=50000,
			maintenance_cost=5000,
			good_output=1000,
		)
		self.assertEqual(result["total_operating_cost"], 180000)
		self.assertEqual(result["cost_per_output_unit"], 180)
		self.assertEqual(result["cost_breakdown"]["labour"], 25000)

	def test_workforce_performance_reconciles_output_attendance_and_hours(self):
		result = calculate_workforce_performance(
			good_output=950,
			planned_output=1000,
			scheduled_headcount=12,
			present_headcount=10,
			scheduled_hours=96,
			actual_hours=80,
		)
		self.assertEqual(result["output_variance"], -50)
		self.assertEqual(result["output_attainment_percent"], 95)
		self.assertAlmostEqual(result["attendance_rate_percent"], 83.333333, places=6)
		self.assertEqual(result["hour_variance"], -16)
		self.assertEqual(result["units_per_present_hour"], 1.1875)

	def test_management_exception_summary_groups_by_type_and_status(self):
		result = build_management_exception_summary(
			[
				{"exception_type": "Material Usage Variance", "resolution_status": "Open"},
				{"exception_type": "Material Usage Variance", "resolution_status": "Open"},
				{"exception_type": "Good Output Variance", "resolution_status": "Resolved"},
			]
		)
		self.assertEqual(
			result,
			[
				{"exception_type": "Good Output Variance", "resolution_status": "Resolved", "count": 1},
				{"exception_type": "Material Usage Variance", "resolution_status": "Open", "count": 2},
			],
		)

	def test_inventory_replenishment_calculates_eoq_reorder_and_shortage(self):
		result = calculate_inventory_replenishment(
			annual_demand=12000,
			order_cost=50,
			holding_cost_per_unit=2,
			current_stock=200,
			daily_demand=40,
			lead_time_days=10,
			safety_stock=50,
		)
		self.assertAlmostEqual(result["economic_order_quantity"], 774.596669, places=6)
		self.assertEqual(result["reorder_point"], 450)
		self.assertTrue(result["reorder_required"])
		self.assertEqual(result["shortage_qty"], 250)

	def test_inventory_turnover_calculates_turnover_and_days(self):
		result = calculate_inventory_turnover(cost_of_consumption=365000, average_inventory_value=36500)
		self.assertEqual(result["inventory_turnover"], 10)
		self.assertEqual(result["days_in_inventory"], 36.5)
		with self.assertRaises(ValueError):
			calculate_inventory_turnover(cost_of_consumption=100, average_inventory_value=0)

	def test_quality_limits_control_release(self):
		accepted = evaluate_quality_result(measured_value=8, minimum_value=7, maximum_value=10)
		rejected = evaluate_quality_result(measured_value=11, minimum_value=7, maximum_value=10)
		explicit_rejection = evaluate_quality_result(measured_value=8, minimum_value=7, maximum_value=10, result_status="Rejected")
		self.assertTrue(accepted["release_allowed"])
		self.assertFalse(rejected["release_allowed"])
		self.assertFalse(explicit_rejection["release_allowed"])
		with self.assertRaises(ValueError):
			evaluate_quality_result(measured_value=1, minimum_value=10, maximum_value=5)

	def test_repair_duration_calculates_minutes_and_hours(self):
		result = calculate_repair_duration(
			date(2026, 1, 1),
			date(2026, 1, 1) + timedelta(days=1),
		)
		self.assertEqual(result["duration_minutes"], 1440)
		self.assertEqual(result["duration_hours"], 24)
		with self.assertRaises(ValueError):
			calculate_repair_duration(date(2026, 1, 2), date(2026, 1, 1))

	def test_safety_incidents_require_investigation_and_executive_review(self):
		low = evaluate_safety_incident("low", injury_occurred=False, downtime_minutes=0, evidence_count=1)
		high = evaluate_safety_incident("high", injury_occurred=True, downtime_minutes=30, evidence_count=1)
		critical = evaluate_safety_incident("critical", injury_occurred=True, downtime_minutes=60, evidence_count=0)
		self.assertTrue(low["can_close"])
		self.assertTrue(high["requires_investigation"])
		self.assertFalse(critical["can_close"])
		self.assertTrue(critical["requires_executive_review"])
		with self.assertRaises(ValueError):
			evaluate_safety_incident("unknown", injury_occurred=False)

	def test_oee_has_separate_availability_performance_and_quality(self):
		result = calculate_oee(
			planned_minutes=480,
			downtime_minutes=80,
			ideal_rate=1,
			actual_qty=360,
			good_qty=342,
		)
		self.assertAlmostEqual(result["availability_percent"], 83.333333, places=6)
		self.assertAlmostEqual(result["performance_percent"], 90)
		self.assertAlmostEqual(result["quality_percent"], 95)
		self.assertAlmostEqual(result["oee_percent"], 71.25)
		self.assertFalse(result["performance_over_100"])

	def test_oee_rejects_good_output_above_total_output_and_flags_bad_ideal_rate(self):
		with self.assertRaises(ValueError):
			calculate_oee(480, 0, 1, 10, 11)
		result = calculate_oee(480, 0, 0.5, 500, 500)
		self.assertTrue(result["performance_over_100"])

	def test_operator_productivity_returns_unit_per_operator_metrics(self):
		result = calculate_operator_productivity(actual_qty=1000, operator_count=10, shift_hours=8)
		self.assertEqual(result["units_per_operator"], 100)
		self.assertEqual(result["units_per_operator_hour"], 12.5)

	def test_production_flags_separate_damage_waste_and_loss(self):
		result = calculate_production_flags(
			raw_used=100,
			required_per_unit=1,
			produced=92,
			wip=3,
			damaged=2,
			waste=1,
			loss_tolerance_percent=2,
		)
		self.assertEqual(result["expected_output_qty"], 100)
		self.assertEqual(result["adjusted_expected_qty"], 97)
		self.assertEqual(result["loss_qty"], 2)
		self.assertEqual(result["loss_percent"], 2.0618556701030926)
		self.assertTrue(result["loss_above_tolerance"])

	def test_safety_checklist_requires_all_controls(self):
		self.assertFalse(validate_safety_checklist(True, False, True)["ready"])
		self.assertTrue(validate_safety_checklist(True, True, True)["ready"])

	def test_maintenance_calculates_date_and_meter_due_without_creating_records(self):
		result = calculate_next_maintenance(
			date(2026, 1, 1),
			cycle_days=30,
			meter_last=100,
			meter_interval=50,
			meter_current=150,
			current_date=date(2026, 2, 1),
		)
		self.assertEqual(result["next_date"], date(2026, 1, 31))
		self.assertEqual(result["next_meter"], 150)
		self.assertTrue(result["date_due"])
		self.assertTrue(result["meter_due"])
		with self.assertRaises(ValueError):
			calculate_next_maintenance(None, cycle_days=30)


class TestCSSManufacturingRunNonPostingValidation(TestCase):
	def setUp(self):
		self.run = frappe.new_doc("CSS Manufacturing Run")
		self.run.name = "RUN-TEST-NONPOSTING"
		self.run.job_card = "JC-TEST-NONPOSTING"
		self.run.work_order = "WO-TEST-NONPOSTING"
		self.run.workstation = "WS-TEST-NONPOSTING"
		self.run.company = "CSS Group"
		self.run.css_organizational_unit = "UNIT-TEST-NONPOSTING"
		self.run.shift_date = "2026-12-19"
		self.run.shift_pattern = "SHIFT-TEST-NONPOSTING"
		self.run.actual_operator_count = 0

	def _validate_job_card(
		self, time_logs, duplicate_run=None, permission_error=None, job_card_work_order=None
	):
		job_card = SimpleNamespace(
			name=self.run.job_card,
			docstatus=1,
			work_order=job_card_work_order or self.run.work_order,
			workstation=self.run.workstation,
			company=self.run.company,
			css_organizational_unit=self.run.css_organizational_unit,
			time_logs=time_logs,
			total_completed_qty=70,
			total_time_in_mins=120,
		)

		def check_permission(_permission):
			if permission_error:
				raise permission_error

		job_card.check_permission = check_permission
		shift = SimpleNamespace(start_time="08:00:00", end_time="16:00:00")

		def get_doc(doctype, _name=None):
			if doctype == "Job Card":
				return job_card
			if doctype == "CSS Production Shift Pattern":
				return shift
			raise AssertionError("Unexpected document lookup: {}".format(doctype))

		with (
			patch.object(frappe, "get_doc", side_effect=get_doc),
			patch.object(frappe.db, "exists", return_value=duplicate_run),
		):
			self.run.validate_job_card()

	def test_job_card_actual_time_and_employee_attribution_are_read_only(self):
		self._validate_job_card(
			[
				SimpleNamespace(
					from_time="2026-12-19 09:00:00",
					to_time="2026-12-19 10:00:00",
					employee="EMP-TEST-1",
				),
				SimpleNamespace(
					from_time="2026-12-19 10:00:00",
					to_time="2026-12-19 11:00:00",
					employee="EMP-TEST-1",
				),
			]
		)

		self.assertEqual(self.run.actual_completed_qty, 70)
		self.assertEqual(self.run.actual_time_in_minutes, 120)
		self.assertEqual(self.run.actual_operator_count, 1)
		self.assertEqual(self.run.operators[0].employee, "EMP-TEST-1")
		self.assertEqual(self.run.operators[0].time_in_minutes, 120)

	def test_duplicate_job_card_source_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._validate_job_card(
				[
					SimpleNamespace(
						from_time="2026-12-19 09:00:00",
						to_time="2026-12-19 10:00:00",
						employee="EMP-TEST-1",
					)
				],
				duplicate_run="RUN-ALREADY-SUBMITTED",
			)

	def test_overlapping_employee_time_logs_are_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._validate_job_card(
				[
					SimpleNamespace(
						from_time="2026-12-19 09:00:00",
						to_time="2026-12-19 10:00:00",
						employee="EMP-TEST-1",
					),
					SimpleNamespace(
						from_time="2026-12-19 09:30:00",
						to_time="2026-12-19 10:30:00",
						employee="EMP-TEST-1",
					),
				]
			)

	def test_manual_operator_count_requires_evidence_without_employee_logs(self):
		self.run.actual_operator_count = 2
		with self.assertRaises(frappe.ValidationError):
			self._validate_job_card(
				[
					SimpleNamespace(
						from_time="2026-12-19 09:00:00",
						to_time="2026-12-19 10:00:00",
						employee=None,
					)
				]
			)

	def test_job_card_read_permission_denial_is_not_suppressed(self):
		with self.assertRaises(PermissionError):
			self._validate_job_card(
				[],
				permission_error=PermissionError("read denied"),
			)

	def test_job_card_for_a_different_work_order_is_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self._validate_job_card([], job_card_work_order="WO-OTHER")

	def test_duplicate_stock_entry_source_is_rejected_without_writing(self):
		self.run.append("stock_entries", {"stock_entry": "STE-TEST-NONPOSTING"})
		self.run.append("stock_entries", {"stock_entry": "STE-TEST-NONPOSTING"})
		stock_entry = SimpleNamespace(
			name="STE-TEST-NONPOSTING",
			docstatus=1,
			work_order=self.run.work_order,
			job_card=self.run.job_card,
			company=self.run.company,
			css_organizational_unit=self.run.css_organizational_unit,
			purpose="Material Transfer for Manufacture",
			is_return=0,
			posting_date=date(2026, 12, 19),
			posting_time="09:00:00",
			check_permission=lambda _permission: None,
		)
		shift = SimpleNamespace(start_time="08:00:00", end_time="16:00:00")

		def get_doc(doctype, _name=None):
			if doctype == "CSS Production Shift Pattern":
				return shift
			if doctype == "Stock Entry":
				return stock_entry
			raise AssertionError("Unexpected document lookup: {}".format(doctype))

		with (
			patch.object(frappe, "get_doc", side_effect=get_doc),
			patch.object(frappe.db, "sql", return_value=[]),
			self.assertRaises(frappe.ValidationError),
		):
			self.run.validate_stock_entries()

	def test_manual_output_requires_evidence(self):
		self.run.append(
			"output_rows",
			{
				"source_type": "Manual Measurement",
				"output_category": "Damaged",
				"item_code": "FG-TEST",
				"stock_uom": "Kg",
				"qty": 2,
			},
		)
		work_order = SimpleNamespace(production_item="FG-TEST", wip_warehouse="WIP-TEST")
		finished_item = SimpleNamespace(stock_uom="Kg", has_batch_no=0)

		with (
			patch.object(frappe, "get_doc", return_value=work_order),
			patch.object(frappe, "get_cached_doc", return_value=finished_item),
			self.assertRaises(frappe.ValidationError),
		):
			self.run.validate_outputs()

	def test_reconciliation_cannot_submit_with_unresolved_exceptions(self):
		reconciliation = frappe.new_doc("CSS Production Reconciliation")
		reconciliation.append(
			"exceptions",
			{
				"exception_type": "Material Transfer Variance",
				"resolution_status": "Open",
			},
		)

		with self.assertRaises(frappe.ValidationError):
			reconciliation.before_submit()

	def test_downtime_intervals_must_not_overlap(self):
		self.run.actual_start = datetime(2026, 12, 19, 9, 0)
		self.run.actual_end = datetime(2026, 12, 19, 12, 0)
		self.run.append(
			"downtime_events",
			{
				"from_time": datetime(2026, 12, 19, 10, 0),
				"to_time": datetime(2026, 12, 19, 10, 30),
				"cause": "TEST outage 1",
			},
		)
		self.run.append(
			"downtime_events",
			{
				"from_time": datetime(2026, 12, 19, 10, 20),
				"to_time": datetime(2026, 12, 19, 10, 40),
				"cause": "TEST outage 2",
			},
		)

		with self.assertRaises(frappe.ValidationError):
			self.run.validate_downtime()


class TestQualityInspectionScopeIntegration(TestCase):
	def test_quality_action_inherits_scope_from_linked_inspection(self):
		action = frappe.new_doc("Quality Action")
		action.css_quality_inspection = "QI-TEST-NONPOSTING"

		with patch.object(frappe.db, "get_value", return_value="UNIT-TEST-QUALITY"):
			inherit_operational_unit(action)

		self.assertEqual(action.css_organizational_unit, "UNIT-TEST-QUALITY")


class TestCSSProductionRoutingApproval(TestCase):
	def _route_plan_fixtures(self, operation_rows):
		plan = SimpleNamespace(
			name="PLAN-TEST",
			docstatus=1,
			bom="BOM-TEST",
			item_code="ITEM-TEST",
			scheduled_qty=100,
			erpnext_production_plan="PP-TEST",
			company="COMPANY-TEST",
			css_organizational_unit="UNIT-TEST",
			css_routing_approval="APPROVAL-TEST",
			planning_from_date="2026-12-01",
			planning_to_date="2026-12-31",
			check_permission=lambda _permission: None,
		)
		bom = SimpleNamespace(
			with_operations=1,
			routing="ROUTING-TEST",
			operations=operation_rows,
			check_permission=lambda _permission: None,
		)
		approval = SimpleNamespace(
			name="APPROVAL-TEST",
			routing="ROUTING-TEST",
			check_permission=lambda _permission: None,
			validate_routing=lambda: None,
		)
		routing = SimpleNamespace(
			operations=[SimpleNamespace(**vars(row)) for row in operation_rows],
			check_permission=lambda _permission: None,
		)

		def get_doc(doctype, _name=None):
			if doctype == "CSS Production Plan":
				return plan
			if doctype == "BOM":
				return bom
			if doctype == "CSS Production Routing Approval":
				return approval
			if doctype == "Routing":
				return routing
			raise AssertionError("Unexpected document lookup: {}".format(doctype))

		return plan, bom, approval, get_doc

	def test_validity_period_must_be_ordered(self):
		approval = SimpleNamespace(valid_from="2026-12-20", valid_to="2026-12-19")
		with self.assertRaises(frappe.ValidationError):
			CSSProductionRoutingApproval.validate_dates(approval)

	def test_work_order_operations_must_match_approved_bom_sequence(self):
		route_operations = [
			SimpleNamespace(
				operation="Assembly",
				sequence_id=1,
				workstation_type="Production",
				workstation="WS-TEST",
				time_in_mins=30,
				batch_size=1,
				fixed_time=0,
			)
		]
		plan, _bom, _approval, get_doc = self._route_plan_fixtures(route_operations)
		work_order = SimpleNamespace(
			css_production_plan=plan.name,
			css_routing_approval="APPROVAL-TEST",
			company=plan.company,
			css_organizational_unit=plan.css_organizational_unit,
			bom_no=plan.bom,
			production_item=plan.item_code,
			production_plan=plan.erpnext_production_plan,
			qty=plan.scheduled_qty,
			operations=[
				SimpleNamespace(
					operation="Assembly",
					sequence_id=1,
					workstation_type="Production",
					workstation="WS-TEST",
					time_in_mins=30,
					batch_size=1,
					fixed_time=0,
				)
			],
		)

		with (
			patch.object(frappe, "get_doc", side_effect=get_doc),
			patch.object(frappe, "get_list", return_value=[frappe._dict(name="APPROVAL-TEST")]),
		):
			validate_work_order_routing(work_order)
			work_order.operations[0].workstation = "WS-OTHER"
			with self.assertRaises(frappe.ValidationError):
				validate_work_order_routing(work_order)
			work_order.operations[0].workstation = "WS-TEST"
			_bom.operations[0].workstation = "WS-OTHER"
			with self.assertRaises(frappe.ValidationError):
				validate_work_order_routing(work_order)

	def test_job_card_workstation_must_match_its_work_order_operation(self):
		route_operations = [
			SimpleNamespace(
				operation="Assembly",
				sequence_id=1,
				workstation_type="Production",
				workstation="WS-TEST",
				time_in_mins=30,
				batch_size=1,
				fixed_time=0,
			)
		]
		plan, _bom, _approval, get_doc = self._route_plan_fixtures(route_operations)
		work_order = SimpleNamespace(
			name="WO-TEST",
			css_production_plan=plan.name,
			css_routing_approval="APPROVAL-TEST",
			check_permission=lambda _permission: None,
		)
		job_card = SimpleNamespace(
			work_order=work_order.name,
			operation_id="WO-OP-TEST",
			operation="Assembly",
			workstation="WS-OTHER",
		)
		work_order_operation = frappe._dict(
			parent=work_order.name,
			operation="Assembly",
			workstation="WS-TEST",
		)

		with (
			patch.object(frappe, "get_doc", side_effect=lambda doctype, name=None: (
				work_order if doctype == "Work Order" else get_doc(doctype, name)
			)),
			patch.object(frappe, "get_list", return_value=[frappe._dict(name="APPROVAL-TEST")]),
			patch.object(frappe.db, "get_value", return_value=work_order_operation),
			self.assertRaises(frappe.ValidationError),
		):
			validate_job_card_routing(job_card)

	def test_empty_routing_cannot_be_approved(self):
		routing = SimpleNamespace(
			disabled=0,
			operations=[],
			check_permission=lambda _permission: None,
		)
		approval = SimpleNamespace(routing="ROUTING-TEST")

		with (
			patch.object(frappe, "get_doc", return_value=routing),
			self.assertRaises(frappe.ValidationError),
		):
			CSSProductionRoutingApproval.validate_routing(approval)

	def test_routing_step_requires_an_explicit_workstation(self):
		routing = SimpleNamespace(
			disabled=0,
			css_organizational_unit="UNIT-TEST",
			operations=[
				SimpleNamespace(
					operation="OP-TEST",
					workstation=None,
					sequence_id=0,
					time_in_mins=30,
					batch_size=1,
				)
			],
			check_permission=lambda _permission: None,
		)
		approval = SimpleNamespace(
			routing="ROUTING-TEST",
			css_organizational_unit="UNIT-TEST",
			company="COMPANY-TEST",
		)
		unit = frappe._dict(company="COMPANY-TEST", unit_type="Factory", is_active=1)

		with (
			patch.object(frappe, "get_doc", return_value=routing),
			patch.object(frappe.db, "get_value", return_value=unit),
			patch(
				"css_group_core.css_group_core.doctype.css_production_routing_approval.css_production_routing_approval.is_root_unit_type",
				return_value=False,
			),
			self.assertRaises(frappe.ValidationError),
		):
			CSSProductionRoutingApproval.validate_routing(approval)

	def test_routing_step_rejects_non_positive_operation_time(self):
		routing = SimpleNamespace(
			disabled=0,
			css_organizational_unit="UNIT-TEST",
			operations=[
				SimpleNamespace(
					operation="OP-TEST",
					workstation="WS-TEST",
					sequence_id=0,
					time_in_mins=0,
					batch_size=1,
				)
			],
			check_permission=lambda _permission: None,
		)
		approval = SimpleNamespace(
			routing="ROUTING-TEST",
			css_organizational_unit="UNIT-TEST",
			company="COMPANY-TEST",
		)
		unit = frappe._dict(company="COMPANY-TEST", unit_type="Factory", is_active=1)

		with (
			patch.object(frappe, "get_doc", return_value=routing),
			patch.object(frappe.db, "get_value", return_value=unit),
			patch(
				"css_group_core.css_group_core.doctype.css_production_routing_approval.css_production_routing_approval.is_root_unit_type",
				return_value=False,
			),
			self.assertRaises(frappe.ValidationError),
		):
			CSSProductionRoutingApproval.validate_routing(approval)

	def test_routing_step_sequence_numbers_must_be_unique(self):
		row_values = {
			"operation": "OP-TEST",
			"workstation": "WS-TEST",
			"sequence_id": 1,
			"time_in_mins": 30,
			"batch_size": 1,
			"workstation_type": "Production",
		}
		routing = SimpleNamespace(
			disabled=0,
			css_organizational_unit="UNIT-TEST",
			operations=[
				SimpleNamespace(**row_values),
				SimpleNamespace(**row_values),
			],
			check_permission=lambda _permission: None,
		)
		approval = SimpleNamespace(
			routing="ROUTING-TEST",
			css_organizational_unit="UNIT-TEST",
			company="COMPANY-TEST",
		)
		unit = frappe._dict(company="COMPANY-TEST", unit_type="Factory", is_active=1)
		operation = SimpleNamespace(check_permission=lambda _permission: None)
		workstation = SimpleNamespace(
			name="WS-TEST",
			disabled=0,
			css_organizational_unit="UNIT-TEST",
			workstation_type="Production",
			check_permission=lambda _permission: None,
		)

		def get_doc(doctype, _name=None):
			if doctype == "Routing":
				return routing
			if doctype == "Operation":
				return operation
			if doctype == "Workstation":
				return workstation
			raise AssertionError("Unexpected document lookup: {}".format(doctype))

		with (
			patch.object(frappe, "get_doc", side_effect=get_doc),
			patch.object(frappe.db, "get_value", return_value=unit),
			patch(
				"css_group_core.css_group_core.doctype.css_production_routing_approval.css_production_routing_approval.is_root_unit_type",
				return_value=False,
			),
			self.assertRaises(frappe.ValidationError),
		):
			CSSProductionRoutingApproval.validate_routing(approval)

	def test_effective_approval_periods_cannot_overlap(self):
		approval = SimpleNamespace(
			name="APR-TEST-2",
			routing="ROUTING-TEST",
			company="COMPANY-TEST",
			css_organizational_unit="UNIT-TEST",
			valid_from="2026-12-15",
			valid_to="2026-12-31",
		)
		existing = frappe._dict(
			name="APR-TEST-1",
			valid_from="2026-12-01",
			valid_to="2026-12-20",
		)

		with (
			patch.object(frappe, "get_all", return_value=[existing]),
			self.assertRaises(frappe.ValidationError),
		):
			CSSProductionRoutingApproval.validate_no_overlap(approval)

	def test_routing_scope_is_locked_after_approval(self):
		before = SimpleNamespace(
			routing_name="Routing TEST",
			disabled=0,
			css_organizational_unit="UNIT-OLD",
			operations=[],
		)
		doc = SimpleNamespace(
			name="ROUTING-TEST",
			routing_name="Routing TEST",
			disabled=0,
			css_organizational_unit="UNIT-NEW",
			operations=[],
			get_doc_before_save=lambda: before,
		)

		with (
			patch.object(frappe.db, "exists", return_value="APR-TEST-1"),
			self.assertRaises(frappe.ValidationError),
		):
			validate_routing_not_approved(doc)
