import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from css_group_core.manufacturing import (
	build_reconciliation_exceptions,
	calculate_theoretical_output,
	reconcile_materials,
	reconcile_outputs,
)
from css_group_core.tolerance import get_applicable_loss_tolerance


class CSSProductionReconciliation(Document):
	def before_validate(self):
		self.calculate_from_sources()
		self.validate_exception_resolution()
		self.set_status()

	def validate(self):
		if not self.reconciliation_code:
			self.reconciliation_code = f"REC-{self.production_run}"
		before = self.get_doc_before_save()
		if before and self.has_value_changed("reconciliation_code"):
			frappe.throw(_("Reconciliation Code cannot be changed after creation."))
		if before and self.has_value_changed("production_run"):
			frappe.throw(_("Production Run cannot be changed after reconciliation creation."))
		if self.production_run:
			existing = frappe.db.exists(
				"CSS Production Reconciliation",
				{"production_run": self.production_run, "name": ["!=", self.name or ""]},
			)
			if existing:
				frappe.throw(_("Manufacturing Run {0} already has reconciliation {1}.").format(
					self.production_run, existing
				))

	def calculate_from_sources(self):
		if not self.production_run:
			frappe.throw(_("Select a submitted CSS Manufacturing Run."))
		run = frappe.get_doc("CSS Manufacturing Run", self.production_run)
		run.check_permission("read")
		if run.docstatus != 1:
			frappe.throw(_("A Production Reconciliation requires a submitted Manufacturing Run."))
		self.company = run.company
		self.css_organizational_unit = run.css_organizational_unit
		self.production_plan = run.production_plan
		self.work_order = run.work_order

		work_order = frappe.get_doc("Work Order", run.work_order)
		work_order.check_permission("read")
		self.item_code = work_order.production_item
		self.stock_uom = frappe.db.get_value("Item", work_order.production_item, "stock_uom")
		from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict

		bom_items = get_bom_items_as_dict(
			work_order.bom_no,
			work_order.company,
			qty=1,
			fetch_exploded=1,
			include_non_stock_items=False,
			fetch_qty_in_stock_uom=True,
			ignore_permissions=False,
		)
		if not bom_items:
			frappe.throw(_("The Work Order BOM has no exploded stock materials to reconcile."))

		expected_rows = []
		bom_requirements = []
		for item in bom_items.values():
			required_per_unit = flt(item.get("qty") or 0)
			if required_per_unit <= 0:
				continue
			bom_requirements.append(
				{
					"item_code": item.item_code,
					"stock_uom": item.stock_uom,
					"required_per_unit": required_per_unit,
				}
			)
			expected_rows.append(
				{
					"item_code": item.item_code,
					"stock_uom": item.stock_uom,
					"expected_qty": required_per_unit * flt(run.planned_qty),
				}
			)

		actual_rows = []
		output_rows = []
		source_movement_rows = []
		native_finished_qty = 0
		for source in run.stock_entries:
			entry = frappe.get_doc("Stock Entry", source.stock_entry)
			entry.check_permission("read")
			if entry.docstatus != 1 or entry.work_order != run.work_order:
				frappe.throw(
					_("The Manufacturing Run source Stock Entry is no longer a valid submitted source.")
				)

			for detail in entry.items:
				movement_type = entry.purpose
				if entry.purpose == "Material Transfer for Manufacture":
					if detail.t_warehouse == work_order.wip_warehouse:
						movement = "Transfer"
						actual_rows.append(
							{
								"item_code": detail.item_code,
								"stock_uom": detail.stock_uom,
								"movement_type": movement,
								"qty": detail.transfer_qty,
							}
						)
					elif detail.s_warehouse == work_order.wip_warehouse:
						movement = "Transfer Return"
						actual_rows.append(
							{
								"item_code": detail.item_code,
								"stock_uom": detail.stock_uom,
								"movement_type": movement,
								"qty": detail.transfer_qty,
							}
						)
					else:
						movement = "Warehouse Transfer"
				elif entry.purpose == "Material Consumption for Manufacture":
					movement = "Consumption Return" if entry.is_return else "Consumption"
					actual_rows.append(
						{
							"item_code": detail.item_code,
							"stock_uom": detail.stock_uom,
							"movement_type": movement,
							"qty": detail.transfer_qty,
						}
					)
				elif entry.purpose == "Manufacture":
					if detail.is_finished_item:
						movement = "Finished Output"
						if detail.item_code == work_order.production_item:
							native_finished_qty += flt(detail.transfer_qty)
					elif detail.secondary_item_type == "By-Product":
						movement = "Recoverable By-product"
					elif detail.secondary_item_type == "Scrap":
						movement = "Scrap"
					elif detail.s_warehouse:
						movement = "Consumption Return" if entry.is_return else "Consumption"
						actual_rows.append(
							{
								"item_code": detail.item_code,
								"stock_uom": detail.stock_uom,
								"movement_type": movement,
								"qty": detail.transfer_qty,
							}
						)
					else:
						movement = "Manufacture Detail"
				source_movement_rows.append(
					{
						"stock_entry": entry.name,
						"stock_entry_detail": detail.name,
						"movement_type": movement,
						"item_code": detail.item_code,
						"stock_uom": detail.stock_uom,
						"qty": detail.transfer_qty,
						"source_warehouse": detail.s_warehouse,
						"target_warehouse": detail.t_warehouse,
						"batch_no": detail.batch_no,
						"serial_and_batch_bundle": detail.serial_and_batch_bundle,
						"secondary_item_type": detail.secondary_item_type,
					}
				)

		for row in run.output_rows:
			output_rows.append(
				{
					"item_code": row.item_code,
					"stock_uom": row.stock_uom,
					"output_category": row.output_category,
					"qty": row.qty,
					"is_stock_traced": bool(
						row.source_type == "Stock Entry Detail"
						and row.stock_entry_detail
						and frappe.db.get_value(
							"Stock Entry Detail", row.stock_entry_detail, "is_finished_item"
						)
					),
				}
			)

		material_rows = reconcile_materials(expected_rows, actual_rows)
		theoretical_output_qty = calculate_theoretical_output(bom_requirements, material_rows)
		finished_uom = frappe.db.get_value("Item", work_order.production_item, "stock_uom")
		output_summary = reconcile_outputs(
			run.planned_qty,
			work_order.production_item,
			finished_uom,
			native_finished_qty,
			output_rows,
			theoretical_output_qty=theoretical_output_qty,
		)
		output_summary["finished_uom"] = finished_uom

		self.set("materials", [])
		for row in material_rows:
			self.append("materials", row)
		self.set("source_movements", [])
		for row in source_movement_rows:
			self.append("source_movements", row)
		self.set("outputs", [])
		for row in run.output_rows:
			self.append(
				"outputs",
				{
					"source_type": row.source_type,
					"stock_entry": row.stock_entry,
					"stock_entry_detail": row.stock_entry_detail,
					"item_code": row.item_code,
					"stock_uom": row.stock_uom,
					"batch_no": row.batch_no,
					"serial_and_batch_bundle": row.serial_and_batch_bundle,
					"output_category": row.output_category,
					"qty": row.qty,
					"measurement_evidence": row.measurement_evidence,
				},
			)
		for field in (
			"planned_qty",
			"theoretical_output_qty",
			"good_output_qty",
			"good_output_variance_qty",
			"accounted_output_qty",
			"unexplained_output_qty",
			"unexplained_output_percent",
			"unclassified_finished_qty",
			"overclassified_finished_qty",
		):
			self.set(field, output_summary[field])

		tolerance = get_applicable_loss_tolerance(
			self.company, self.css_organizational_unit, self.item_code, run.shift_date
		)
		self.loss_tolerance = tolerance.name if tolerance else None
		self.applied_tolerance_percent = tolerance.tolerance_percent if tolerance else None
		new_exceptions = build_reconciliation_exceptions(
			material_rows,
			output_summary,
			tolerance_percent=tolerance.tolerance_percent if tolerance else None,
		)
		existing_exceptions = {
			row.exception_key: row for row in (self.exceptions or []) if row.exception_key
		}
		self.set("exceptions", [])
		for row in new_exceptions:
			old = existing_exceptions.get(row["exception_key"])
			if old:
				row.update(
					{
						"evidence": old.evidence,
						"responsible_owner": old.responsible_owner,
						"explanation": old.explanation,
						"resolution_status": old.resolution_status,
						"resolution_notes": old.resolution_notes,
						"resolved_by": old.resolved_by,
						"resolved_on": old.resolved_on,
					}
				)
			else:
				row["resolution_status"] = "Open"
			self.append("exceptions", row)

	def validate_exception_resolution(self):
		before = self.get_doc_before_save()
		old_rows = {
			row.exception_key: row for row in (before.exceptions if before else [])
		}
		for row in self.exceptions:
			old = old_rows.get(row.exception_key)
			if row.resolution_status == "Resolved":
				if row.exception_type == "Output UOM Requires Approved Conversion":
					frappe.throw(
						_(
							"An output UOM mismatch cannot be resolved until a governed conversion is implemented and applied."
						)
					)
				if not row.responsible_owner or not (row.explanation or "").strip():
					frappe.throw(
						_("Assign an owner and document the explanation before resolving {0}.").format(
							row.exception_type
						)
					)
				if not (row.resolution_notes or "").strip():
					frappe.throw(
						_("Add resolution notes before resolving {0}.").format(row.exception_type)
					)
				if not row.evidence:
					frappe.throw(
						_("Attach supporting evidence before resolving {0}.").format(row.exception_type)
					)
				resolution_fields = (
					"responsible_owner",
					"explanation",
					"resolution_notes",
					"evidence",
				)
				resolution_unchanged = (
					old
					and old.resolution_status == "Resolved"
					and all(old.get(field) == row.get(field) for field in resolution_fields)
				)
				if resolution_unchanged:
					row.resolved_by = old.resolved_by
					row.resolved_on = old.resolved_on
				else:
					row.resolved_by = frappe.session.user
					row.resolved_on = now_datetime()
			elif row.resolved_by or row.resolved_on:
				row.resolved_by = None
				row.resolved_on = None

	def set_status(self):
		self.status = {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(self.docstatus, "Draft")

	def before_submit(self):
		unresolved = [row for row in self.exceptions if row.resolution_status != "Resolved"]
		if unresolved:
			frappe.throw(
				_("Resolve every variance exception before submitting this reconciliation: {0}.").format(
					", ".join(row.exception_type for row in unresolved)
				)
			)

	def on_submit(self):
		frappe.db.set_value(
			"CSS Manufacturing Run",
			self.production_run,
			"reconciliation",
			self.name,
			update_modified=False,
		)
		self.db_set("status", "Submitted")

	def on_cancel(self):
		frappe.db.set_value(
			"CSS Manufacturing Run",
			self.production_run,
			"reconciliation",
			None,
			update_modified=False,
		)
		self.db_set("status", "Cancelled")


@frappe.whitelist()
def create_production_reconciliation(run_name):
	run = frappe.get_doc("CSS Manufacturing Run", run_name)
	run.check_permission("read")
	if run.docstatus != 1:
		frappe.throw(_("Submit the Manufacturing Run before creating a reconciliation."))
	if run.reconciliation:
		doc = frappe.get_doc("CSS Production Reconciliation", run.reconciliation)
		doc.check_permission("read")
		return doc.name
	existing = frappe.db.get_value(
		"CSS Production Reconciliation",
		{"production_run": run.name, "docstatus": ["<", 2]},
		"name",
	)
	if existing:
		frappe.get_doc("CSS Production Reconciliation", existing).check_permission("read")
		return existing
	frappe.has_permission("CSS Production Reconciliation", "create", throw=True)
	doc = frappe.new_doc("CSS Production Reconciliation")
	doc.production_run = run.name
	prior_count = frappe.db.count(
		"CSS Production Reconciliation", filters={"production_run": run.name}
	)
	doc.reconciliation_code = f"REC-{run.name}-{prior_count + 1:02d}"
	doc.insert()
	return doc.name
