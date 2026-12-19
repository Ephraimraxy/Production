from unittest import TestCase

import frappe

from css_group_core.management import build_rows, validate_filters


class TestOperationsOverview(TestCase):
	def test_validate_filters_rejects_reverse_dates(self):
		with self.assertRaises(frappe.ValidationError):
			validate_filters(
				{
					"company": "COMPANY",
					"from_date": "2026-12-31",
					"to_date": "2026-12-01",
				}
			)

	def test_build_rows_summarizes_submission_evidence_and_exceptions(self):
		runs = [
			frappe._dict(
				name="RUN-1",
				planned_qty=100,
				actual_completed_qty=90,
				good_output_qty=80,
				damaged_output_qty=5,
			)
		]
		reconciliations = [
			frappe._dict(
				name="REC-1",
				manufacturing_run="RUN-1",
				loss_qty=10,
				loss_percent=10,
				unresolved_exception_count=1,
			)
		]
		inspections = [
			frappe._dict(name="QI-1", status="Rejected", inspection_type="Incoming")
		]
		maintenance = [
			frappe._dict(name="MNT-1", asset="ASSET-1", status="Open")
		]
		safety_inspections = [
			frappe._dict(name="SAFE-I-1", readiness_status="Not Ready")
		]
		safety_incidents = [
			frappe._dict(
				name="SAFE-NC-1",
				severity="Critical",
				requires_investigation=1,
			)
		]

		rows = build_rows(
			runs,
			reconciliations,
			inspections,
			maintenance,
			safety_inspections,
			safety_incidents,
		)

		summary = next(row for row in rows if row["metric"] == "Manufacturing Summary")
		self.assertEqual(summary["total"], 1)
		self.assertEqual(summary["attainment_percent"], 80)
		self.assertIn("Production Reconciliation", [row["metric"] for row in rows])
		self.assertIn("Rejected Quality Inspection", [row["metric"] for row in rows])
		self.assertIn("Safety Incident", [row["metric"] for row in rows])
