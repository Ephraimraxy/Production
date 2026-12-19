from unittest import TestCase
from unittest.mock import patch

import frappe

from css_group_core.traceability import (
	build_backward_trace,
	get_row_batch_numbers,
	validate_filters,
)


class TestBackwardBatchGenealogy(TestCase):
	def test_traces_finished_batch_through_intermediate_batch_to_supplier(self):
		batches = {
			"FINISHED-1": frappe._dict(name="FINISHED-1", item_code="FINISHED-ITEM"),
			"RAW-1": frappe._dict(name="RAW-1", item_code="INTERMEDIATE-ITEM"),
			"RAW-2": frappe._dict(name="RAW-2", item_code="RAW-ITEM"),
		}
		runs = {
			"RUN-FINISHED": frappe._dict(
				name="RUN-FINISHED",
				work_order="WO-FINISHED",
				outputs=[frappe._dict(batch_no="FINISHED-1", stock_entry="STE-FINISHED")],
				inputs=[
					frappe._dict(
						name="RAW-1", item_code="INTERMEDIATE-ITEM", stock_entry="STE-FINISHED"
					)
				],
			),
			"RUN-RAW": frappe._dict(
				name="RUN-RAW",
				work_order="WO-RAW",
				outputs=[frappe._dict(batch_no="RAW-1", stock_entry="STE-RAW")],
				inputs=[
					frappe._dict(name="RAW-2", item_code="RAW-ITEM", stock_entry="STE-RAW")
				],
			),
		}

		rows = build_backward_trace(
			batches["FINISHED-1"],
			lambda batch_no: {
				"FINISHED-1": ["RUN-FINISHED"],
				"RAW-1": ["RUN-RAW"],
			}.get(batch_no, []),
			runs.get,
			lambda batch: frappe._dict(
				{
					"supplier": "CSS Supplier",
					"source_doctype": "Purchase Receipt",
					"source_document": "PR-RAW-2",
				}
			)
			if batch.name == "RAW-2"
			else None,
		)

		self.assertEqual(
			[batch.name for batch in batches.values()],
			["FINISHED-1", "RAW-1", "RAW-2"],
		)
		self.assertIn("Produced by Manufacturing Run", [row["relationship"] for row in rows])
		self.assertIn("Consumed input", [row["relationship"] for row in rows])
		supplier_row = next(row for row in rows if row["relationship"] == "Supplier / Source")
		self.assertEqual(supplier_row["batch_no"], "RAW-2")
		self.assertEqual(supplier_row["supplier"], "CSS Supplier")

	def test_cyclic_batch_references_do_not_recurse_forever(self):
		batch_a = frappe._dict(name="BATCH-A", item_code="ITEM-A")
		run_a = frappe._dict(
			name="RUN-A",
			work_order="WO-A",
			outputs=[frappe._dict(batch_no="BATCH-A", stock_entry="STE-A")],
			inputs=[frappe._dict(name="BATCH-B", item_code="ITEM-B", stock_entry="STE-A")],
		)
		run_b = frappe._dict(
			name="RUN-B",
			work_order="WO-B",
			outputs=[frappe._dict(batch_no="BATCH-B", stock_entry="STE-B")],
			inputs=[frappe._dict(name="BATCH-A", item_code="ITEM-A", stock_entry="STE-B")],
		)

		rows = build_backward_trace(
			batch_a,
			lambda batch_no: {"BATCH-A": ["RUN-A"], "BATCH-B": ["RUN-B"]}[batch_no],
			{"RUN-A": run_a, "RUN-B": run_b}.get,
			lambda batch: None,
		)

		self.assertEqual(len(rows), 5)


class TestTraceabilityValidation(TestCase):
	def test_requires_company_unit_and_batch_filters(self):
		with self.assertRaises(frappe.ValidationError):
			validate_filters({"company": "COMPANY"})

	@patch("css_group_core.traceability.frappe.get_doc")
	def test_serial_batch_bundle_must_match_source_voucher(self, get_doc):
		bundle = frappe._dict(
			{
				"is_cancelled": 0,
				"item_code": "ITEM-1",
				"voucher_type": "Stock Entry",
				"voucher_no": "STE-1",
				"entries": [frappe._dict(batch_no="BATCH-1", is_cancelled=0)],
			}
		)
		get_doc.return_value = bundle
		row = frappe._dict(
			{"item_code": "ITEM-1", "batch_no": None, "serial_and_batch_bundle": "BUNDLE-1"}
		)
		source = frappe._dict(doctype="Stock Entry", name="STE-1")

		self.assertEqual(get_row_batch_numbers(row, source), ["BATCH-1"])
		bundle.voucher_no = "OTHER-STE"
		with self.assertRaises(frappe.ValidationError):
			get_row_batch_numbers(row, source)
