from collections import defaultdict
from datetime import datetime, timedelta
import math

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_datetime, get_time, getdate, now_datetime

from css_group_core.integrity import evaluate_integrity_flags, format_flags
from css_group_core.manufacturing import OUTPUT_CATEGORIES
from css_group_core.operations import build_run_kpis
from css_group_core.substitution import unplanned_items
from css_group_core.routing import get_approved_routing_for_plan
from css_group_core.configuration_snapshot import parse_and_verify_snapshot


SOURCE_PURPOSES = {
	"Material Transfer for Manufacture",
	"Material Consumption for Manufacture",
	"Manufacture",
}


def _shift_bounds(shift_date, pattern):
	start_time = get_time(pattern.start_time)
	end_time = get_time(pattern.end_time)
	start = datetime.combine(getdate(shift_date), start_time)
	end = datetime.combine(getdate(shift_date), end_time)
	if end <= start:
		end += timedelta(days=1)
	return start, end


class CSSManufacturingRun(Document):
	def before_validate(self):
		self.set_plan_context()

	def validate(self):
		self.validate_work_order()
		self.validate_job_card()
		self.validate_stock_entries()
		self.validate_outputs()
		self.validate_downtime()
		self.set_substitution_note()
		self.set_performance()
		self.set_integrity_flags()
		self.set_status()

	def set_plan_context(self):
		if not self.production_plan or not self.plan_allocation:
			return

		plan = frappe.get_doc("CSS Production Plan", self.production_plan)
		plan.check_permission("read")
		if plan.docstatus != 1:
			frappe.throw(_("Select an approved CSS Production Plan."))
		allocation = next(
			(row for row in plan.shift_allocations if row.name == self.plan_allocation),
			None,
		)
		if not allocation:
			frappe.throw(_("The selected shift allocation does not belong to this CSS Production Plan."))
		if allocation.planned_qty <= 0:
			frappe.throw(_("A manufacturing run requires a positive planned shift quantity."))

		self.company = plan.company
		self.css_organizational_unit = plan.css_organizational_unit
		self.shift_date = allocation.shift_date
		self.shift_pattern = allocation.shift_pattern
		self.workstation = allocation.workstation
		self.planned_qty = allocation.planned_qty

	def validate_work_order(self):
		plan = frappe.get_doc("CSS Production Plan", self.production_plan)
		plan.check_permission("read")
		if plan.docstatus != 1:
			frappe.throw(_("Select an approved CSS Production Plan."))
		try:
			parse_and_verify_snapshot(
				plan.configuration_snapshot, plan.configuration_snapshot_hash
			)
		except ValueError as error:
			frappe.throw(_(str(error)))
		self.configuration_snapshot_hash = plan.configuration_snapshot_hash
		if not plan.erpnext_production_plan:
			frappe.throw(_("Generate the linked ERPNext Production Plan before recording a run."))
		production_plan = frappe.get_doc("Production Plan", plan.erpnext_production_plan)
		production_plan.check_permission("read")
		work_order = frappe.get_doc("Work Order", self.work_order)
		work_order.check_permission("read")
		routing_approval = get_approved_routing_for_plan(plan)
		if (
			plan.css_routing_approval != routing_approval.name
			or work_order.css_routing_approval != routing_approval.name
		):
			frappe.throw(_("The Work Order must retain its approved Routing reference."))
		if (
			production_plan.docstatus != 1
			or production_plan.css_production_plan != plan.name
			or production_plan.company != plan.company
		):
			frappe.throw(_("The linked ERPNext Production Plan must remain submitted and match this CSS plan."))
		plan_rows = [
			row
			for row in production_plan.po_items
			if row.item_code == plan.item_code and row.bom_no == plan.bom
		]
		if (
			len(plan_rows) != 1
			or plan_rows[0].name != work_order.production_plan_item
			or abs(float(plan_rows[0].planned_qty) - float(plan.scheduled_qty or 0)) > 0.000001
		):
			frappe.throw(_("The ERPNext Production Plan Item must match the approved CSS plan target."))
		if work_order.docstatus != 1:
			frappe.throw(_("Submit the ERPNext Work Order before recording a production run."))
		if work_order.status in ("Completed", "Stopped", "Closed"):
			frappe.throw(_("A completed or stopped Work Order cannot accept another production run."))
		if work_order.css_production_plan != plan.name:
			frappe.throw(_("The Work Order must be generated from this CSS Production Plan."))
		if work_order.production_plan != plan.erpnext_production_plan:
			frappe.throw(_("The Work Order and CSS plan must reference the same ERPNext Production Plan."))
		if (
			work_order.company != plan.company
			or work_order.css_organizational_unit != plan.css_organizational_unit
			or work_order.production_item != plan.item_code
			or work_order.bom_no != plan.bom
			or work_order.source_warehouse != plan.material_warehouse
			or work_order.fg_warehouse != plan.finished_goods_warehouse
		):
			frappe.throw(
				_(
					"The Work Order Company, unit, product, BOM, or warehouses differ from the approved CSS plan."
				)
			)
		if abs(float(work_order.qty or 0) - float(plan.scheduled_qty or 0)) > 0.000001:
			frappe.throw(_("The Work Order quantity must match the approved CSS plan's scheduled quantity."))
		other_run = frappe.db.exists(
			"CSS Manufacturing Run",
			{"plan_allocation": self.plan_allocation, "docstatus": 1, "name": ["!=", self.name or ""]},
		)
		if other_run:
			frappe.throw(_("This planned shift allocation is already recorded in submitted run {0}.").format(
				other_run
			))

	def validate_job_card(self):
		job_card = frappe.get_doc("Job Card", self.job_card)
		job_card.check_permission("read")
		if job_card.docstatus != 1:
			frappe.throw(_("Submit the ERPNext Job Card before recording actual shift results."))
		other_run = frappe.db.exists(
			"CSS Manufacturing Run",
			{"job_card": job_card.name, "docstatus": 1, "name": ["!=", self.name or ""]},
		)
		if other_run:
			frappe.throw(_("Job Card {0} is already assigned to submitted run {1}.").format(
				job_card.name, other_run
			))
		if (
			job_card.work_order != self.work_order
			or job_card.workstation != self.workstation
			or job_card.company != self.company
			or job_card.css_organizational_unit != self.css_organizational_unit
		):
			frappe.throw(_("The Job Card must match this Work Order, Workstation, Company, and unit."))
		time_logs = list(job_card.time_logs)
		if not time_logs:
			frappe.throw(_("The submitted Job Card must contain actual start and end time logs."))

		shift_start, shift_end = _shift_bounds(self.shift_date, frappe.get_doc(
			"CSS Production Shift Pattern", self.shift_pattern
		))
		actual_intervals = []
		intervals_by_employee = defaultdict(list)
		minutes_by_employee = defaultdict(float)
		for row in time_logs:
			if not row.from_time or not row.to_time:
				frappe.throw(_("Every Job Card time log must have actual start and end times."))
			start = get_datetime(row.from_time)
			end = get_datetime(row.to_time)
			if end <= start:
				frappe.throw(_("Job Card time logs must have positive durations."))
			if start < shift_start or end > shift_end:
				frappe.throw(_("Job Card time logs must fall within the scheduled shift."))
			actual_intervals.append((start, end))
			if row.employee:
				intervals_by_employee[row.employee].append((start, end))
				minutes_by_employee[row.employee] += (end - start).total_seconds() / 60
		for employee, intervals in intervals_by_employee.items():
			intervals.sort()
			for previous, current in zip(intervals, intervals[1:]):
				if previous[1] > current[0]:
					frappe.throw(
						_("Job Card time logs overlap for Employee {0}.").format(employee)
					)

		self.actual_start = min(start for start, _ in actual_intervals)
		self.actual_end = max(end for _, end in actual_intervals)
		self.actual_completed_qty = flt(job_card.total_completed_qty)
		self.actual_time_in_minutes = flt(job_card.total_time_in_mins)
		if (
			not math.isfinite(self.actual_completed_qty)
			or self.actual_completed_qty < 0
			or not math.isfinite(self.actual_time_in_minutes)
			or self.actual_time_in_minutes < 0
		):
			frappe.throw(_("Job Card completed quantity and time must be finite and non-negative."))
		if int(self.actual_operator_count or 0) < 0:
			frappe.throw(_("Actual operator count cannot be negative."))
		employee_count = len({row.employee for row in time_logs if row.employee})
		self.set("operators", [])
		for employee, minutes in sorted(minutes_by_employee.items()):
			self.append(
				"operators",
				{"employee": employee, "time_in_minutes": minutes},
			)
		if employee_count:
			if self.actual_operator_count and int(self.actual_operator_count) != employee_count:
				frappe.throw(
					_("Actual operator count differs from the distinct Employees recorded on the Job Card.")
				)
			self.actual_operator_count = employee_count
		elif self.actual_operator_count and not (self.operator_evidence or "").strip():
			frappe.throw(_("Document the source of the manually entered operator count."))

	def validate_stock_entries(self):
		if not self.stock_entries:
			return

		pattern = frappe.get_doc("CSS Production Shift Pattern", self.shift_pattern)
		shift_start, shift_end = _shift_bounds(self.shift_date, pattern)
		seen = set()
		self._stock_entry_docs = {}
		for row in self.stock_entries:
			if row.stock_entry in seen:
				frappe.throw(_("A Stock Entry can appear only once in a production run."))
			seen.add(row.stock_entry)
			entry = frappe.get_doc("Stock Entry", row.stock_entry)
			entry.check_permission("read")
			if entry.docstatus != 1 or entry.work_order != self.work_order:
				frappe.throw(_("Every source Stock Entry must be submitted and linked to this Work Order."))
			if entry.job_card and entry.job_card != self.job_card:
				frappe.throw(_("Stock Entry {0} references a different Job Card.").format(entry.name))
			if entry.company != self.company or entry.css_organizational_unit != self.css_organizational_unit:
				frappe.throw(_("Every source Stock Entry must match the run Company and organizational unit."))
			if entry.purpose not in SOURCE_PURPOSES:
				frappe.throw(_("Only submitted manufacturing transfer, consumption, or manufacture entries are valid."))
			if entry.is_return and entry.purpose == "Manufacture":
				frappe.throw(
					_(
						"A returned Manufacture Stock Entry cannot be classified as new run output; correct the original run."
					)
				)
			posting_datetime = datetime.combine(getdate(entry.posting_date), get_time(entry.posting_time))
			if posting_datetime < shift_start or posting_datetime > shift_end:
				frappe.throw(_("Stock Entry {0} falls outside the scheduled shift.").format(entry.name))

			other_run = frappe.db.sql(
				"""
				SELECT run.name
				FROM `tabCSS Manufacturing Run` run
				INNER JOIN `tabCSS Manufacturing Run Stock Entry` source
					ON source.parent = run.name
				WHERE run.docstatus = 1 AND source.stock_entry = %s AND run.name != %s
				LIMIT 1
				""",
				(entry.name, self.name or ""),
			)
			if other_run:
				frappe.throw(
					_("Stock Entry {0} is already assigned to submitted run {1}.").format(
						entry.name, other_run[0][0]
					)
				)

			row.purpose = entry.purpose
			row.posting_date = entry.posting_date
			row.posting_time = entry.posting_time
			row.is_return = entry.is_return
			self._stock_entry_docs[entry.name] = entry

	def validate_outputs(self):
		if not self.output_rows:
			self.good_output_qty = 0
			self.damaged_output_qty = 0
			self.waste_output_qty = 0
			self.wip_output_qty = 0
			self.good_output_variance_qty = -float(self.planned_qty or 0)
			self.unclassified_finished_qty = 0
			self.overclassified_finished_qty = 0
			return

		work_order = frappe.get_doc("Work Order", self.work_order)
		finished_item = frappe.get_cached_doc("Item", work_order.production_item)
		stock_entries = getattr(self, "_stock_entry_docs", None) or {
			row.stock_entry: frappe.get_doc("Stock Entry", row.stock_entry)
			for row in self.stock_entries
		}
		entry_rows = {
			(entry_name, detail.name): (entry, detail)
			for entry_name, entry in stock_entries.items()
			for detail in entry.items
		}
		seen = set()
		quantities_by_detail = defaultdict(float)
		totals = defaultdict(float)
		traced_totals = defaultdict(float)
		for row in self.output_rows:
			key = (row.stock_entry, row.stock_entry_detail)
			if row.output_category not in OUTPUT_CATEGORIES:
				frappe.throw(_("Select a valid output classification."))
			if not math.isfinite(float(row.qty or 0)) or row.qty <= 0:
				frappe.throw(_("Classified output quantity must be greater than zero and finite."))
			if row.source_type == "Stock Entry Detail":
				source = entry_rows.get(key)
				if not source or not row.stock_entry or not row.stock_entry_detail:
					frappe.throw(
						_("Stock-traced output must reference a detail line in a selected Stock Entry.")
					)
				entry, detail = source
				if entry.purpose != "Manufacture":
					frappe.throw(_("Output classification must reference a Manufacture Stock Entry."))
				classification_key = (*key, row.output_category)
				if classification_key in seen:
					frappe.throw(
						_("Use one output classification row per Stock Entry detail and category.")
					)
				seen.add(classification_key)
				quantities_by_detail[key] += float(row.qty)
				if quantities_by_detail[key] > float(detail.transfer_qty or 0) + 0.000001:
					frappe.throw(
						_("Classified quantities exceed Stock Entry detail row {0}.").format(
							detail.name
						)
					)
				if row.output_category in ("Good", "Damaged") and (
					detail.item_code != work_order.production_item or not detail.is_finished_item
				):
					frappe.throw(
						_("Good and damaged output must reference a finished-item row for the Work Order Item.")
					)
				if (
					row.output_category == "Recoverable By-product"
					and detail.item_code == work_order.production_item
				):
					frappe.throw(
						_("A recoverable by-product must be a distinct Item from the main finished product.")
					)
				if (
					row.output_category == "Recoverable By-product"
					and detail.secondary_item_type != "By-Product"
				):
					frappe.throw(
						_("Recoverable by-product must reference an ERPNext By-Product Stock Entry row.")
					)
				if row.output_category == "WIP" and detail.t_warehouse != work_order.wip_warehouse:
					frappe.throw(_("WIP output must be transferred to the Work Order's WIP Warehouse."))
				if row.output_category == "Waste" and detail.secondary_item_type != "Scrap":
					frappe.throw(_("Stock-traced waste must reference an ERPNext scrap-item Stock Entry row."))

				item = frappe.get_cached_doc("Item", detail.item_code)
				if item.has_batch_no and not (detail.batch_no or detail.serial_and_batch_bundle):
					frappe.throw(
						_("Batch-tracked output {0} requires batch or bundle traceability.").format(
							detail.item_code
						)
					)
				row.item_code = detail.item_code
				row.stock_uom = detail.stock_uom
				row.batch_no = detail.batch_no
				row.serial_and_batch_bundle = detail.serial_and_batch_bundle
				if detail.is_finished_item:
					traced_totals[(detail.item_code, row.output_category)] += float(row.qty)
			elif row.source_type == "Manual Measurement":
				if row.stock_entry or row.stock_entry_detail:
					frappe.throw(_("Manual measurements must not reference Stock Entry rows."))
				if row.output_category not in ("Damaged", "Waste"):
					frappe.throw(_("Manual measurements are limited to damaged product and waste."))
				if row.item_code != work_order.production_item or row.stock_uom != finished_item.stock_uom:
					frappe.throw(_("Manual damage and waste quantities must use the Work Order's finished Item and stock UOM."))
				if not (row.measurement_evidence or "").strip():
					frappe.throw(_("Document the evidence for each manually measured output."))
				if finished_item.has_batch_no:
					valid_batch = row.batch_no and frappe.db.exists(
						"Batch", {"name": row.batch_no, "item": work_order.production_item}
					)
					bundle = (
						frappe.db.get_value(
							"Serial and Batch Bundle",
							row.serial_and_batch_bundle,
							["item_code", "is_cancelled"],
							as_dict=True,
						)
						if row.serial_and_batch_bundle
						else None
					)
					valid_bundle = (
						bundle
						and bundle.item_code == work_order.production_item
						and not bundle.is_cancelled
					)
					if not valid_batch and not valid_bundle:
						frappe.throw(
							_("Manual measurements for batch-tracked Items require a valid Batch or bundle.")
						)
			else:
				frappe.throw(_("Select Stock Entry Detail or Manual Measurement as the output source."))

			totals[(row.item_code, row.output_category)] += float(row.qty)

		self.good_output_qty = totals[(work_order.production_item, "Good")]
		self.damaged_output_qty = totals[(work_order.production_item, "Damaged")]
		self.waste_output_qty = totals[(work_order.production_item, "Waste")]
		self.wip_output_qty = totals[(work_order.production_item, "WIP")]
		native_finished_qty = sum(
			float(detail.transfer_qty or 0)
			for entry in stock_entries.values()
			if entry.purpose == "Manufacture"
			for detail in entry.items
			if detail.item_code == work_order.production_item and detail.is_finished_item
		)
		traced_finished_qty = sum(
			qty
			for (item_code, _category), qty in traced_totals.items()
			if item_code == work_order.production_item
		)
		self.unclassified_finished_qty = max(native_finished_qty - traced_finished_qty, 0)
		self.overclassified_finished_qty = max(traced_finished_qty - native_finished_qty, 0)
		self.good_output_variance_qty = self.good_output_qty - float(self.planned_qty or 0)

	def validate_downtime(self):
		total = 0
		intervals = []
		for row in self.downtime_events:
			start = get_datetime(row.from_time)
			end = get_datetime(row.to_time)
			if not (row.cause or "").strip():
				frappe.throw(_("Choose a reason for each downtime event."))
			if not frappe.db.get_value("CSS Downtime Reason", row.cause, "is_enabled"):
				frappe.throw(
					_("Downtime reason {0} is not available. Choose an enabled reason.").format(row.cause)
				)
			if end <= start:
				frappe.throw(_("Downtime end must be after its start."))
			if start < get_datetime(self.actual_start) or end > get_datetime(self.actual_end):
				frappe.throw(_("Downtime must fall within the Job Card actual time window."))
			intervals.append((start, end, row.cause))
			row.duration_minutes = (end - start).total_seconds() / 60
			total += row.duration_minutes
		intervals.sort()
		for previous, current in zip(intervals, intervals[1:]):
			if previous[1] > current[0]:
				frappe.throw(
					_("Downtime events {0} and {1} overlap.").format(previous[2], current[2])
				)
		self.total_downtime_minutes = total

	def set_performance(self):
		"""Fill availability, performance, quality, OEE and per-operator figures.

		These are informational. A missing capacity profile or an odd quantity never blocks the run;
		the reason is written to the performance note instead.
		"""
		rate = self.get_validated_rate_per_hour()
		kpis = build_run_kpis(
			get_datetime(self.actual_start) if self.actual_start else None,
			get_datetime(self.actual_end) if self.actual_end else None,
			self.total_downtime_minutes,
			rate,
			self.actual_completed_qty,
			self.good_output_qty,
			self.actual_operator_count,
		)
		for field in (
			"ideal_rate_per_hour",
			"availability_percent",
			"performance_percent",
			"quality_percent",
			"oee_percent",
			"units_per_operator",
			"units_per_operator_hour",
		):
			self.set(field, kpis[field])
		self.kpi_note = kpis["note"]

	def set_substitution_note(self):
		"""Record which issued materials were not on the Work Order (approved substitutes)."""
		self.substitutions_used = ""
		if not self.work_order or not self.stock_entries:
			return
		planned = {
			row.item_code
			for row in frappe.get_all(
				"Work Order Item", filters={"parent": self.work_order}, fields=["item_code"], ignore_permissions=True
			)
		}
		used = set()
		for entry in getattr(self, "_stock_entry_docs", {}).values():
			if entry.purpose in ("Material Transfer for Manufacture", "Material Consumption for Manufacture"):
				used.update(row.item_code for row in entry.items if row.get("s_warehouse"))
		extra = unplanned_items(used, planned) if planned else []
		self.substitutions_used = ", ".join(extra)

	def set_integrity_flags(self):
		"""Warn the reviewer about doubtful figures. Never blocks and never edits a figure."""
		if not self.reported_at:
			self.reported_at = now_datetime()
		shift_start = shift_end = None
		if self.shift_pattern and self.shift_date:
			pattern = frappe.get_cached_doc("CSS Production Shift Pattern", self.shift_pattern)
			shift_start, shift_end = _shift_bounds(self.shift_date, pattern)
		scheduled = (shift_end - shift_start).total_seconds() / 60 if shift_start else None
		previous = None
		if self.workstation and self.shift_date:
			rows = frappe.get_all(
				"CSS Manufacturing Run",
				filters={
					"workstation": self.workstation,
					"shift_date": ["<=", self.shift_date],
					"docstatus": ["<", 2],
					"name": ["!=", self.name or ""],
				},
				fields=["good_output_qty"],
				order_by="shift_date desc, creation desc",
				limit=1,
				ignore_permissions=True,
			)
			previous = rows[0].good_output_qty if rows else None
		minutes = None
		if self.actual_start and self.actual_end:
			minutes = (get_datetime(self.actual_end) - get_datetime(self.actual_start)).total_seconds() / 60
		flags = evaluate_integrity_flags(
			good_qty=self.good_output_qty,
			shift_date=getdate(self.shift_date) if self.shift_date else None,
			shift_end=shift_end,
			reported_at=get_datetime(self.reported_at),
			actual_minutes=minutes,
			scheduled_minutes=scheduled,
			ideal_rate_per_hour=self.ideal_rate_per_hour,
			previous_good_qty=previous,
			downtime_minutes=self.total_downtime_minutes,
		)
		self.integrity_flag_count = len(flags)
		self.integrity_flags = format_flags(flags)

	def get_validated_rate_per_hour(self):
		if not (self.workstation and self.work_order and self.shift_date):
			return None
		item_code = frappe.db.get_value("Work Order", self.work_order, "production_item")
		profiles = frappe.get_all(
			"CSS Machine Capacity Profile",
			filters={
				"workstation": self.workstation,
				"item_code": item_code,
				"company": self.company,
				"docstatus": 1,
				"is_active": 1,
				"valid_from": ["<=", self.shift_date],
				"valid_to": [">=", self.shift_date],
			},
			fields=["validated_rate_per_hour"],
			order_by="valid_from desc, modified desc",
			limit=1,
			ignore_permissions=True,
		)
		return profiles[0].validated_rate_per_hour if profiles else None

	def set_status(self):
		self.status = {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(self.docstatus, "Draft")

	def before_submit(self):
		from css_group_core.shift_readiness import require_check

		require_check(self)

	def on_submit(self):
		self.db_set("status", "Submitted")

	def on_cancel(self):
		reconciliation = self.reconciliation or frappe.db.get_value(
			"CSS Production Reconciliation",
			{"production_run": self.name, "docstatus": ["<", 2]},
			"name",
		)
		if reconciliation:
			frappe.throw(
				_("Cancel Production Reconciliation {0} before cancelling this run.").format(
					reconciliation
				)
			)
		self.db_set("status", "Cancelled")
