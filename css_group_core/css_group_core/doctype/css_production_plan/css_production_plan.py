from collections import defaultdict
from datetime import datetime, time, timedelta
import math

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, get_time, now_datetime, nowdate

from css_group_core.css_group_core.doctype.css_production_shift_pattern.css_production_shift_pattern import (
	WEEKDAYS,
	calculate_shift_hours,
	get_shift_interval,
)
from css_group_core.configuration_snapshot import (
	create_production_plan_snapshot,
	parse_and_verify_snapshot,
)
from css_group_core.planning import (
	allocate_shift_quantities,
	build_period_targets,
	calculate_material_capacity,
	calculate_shift_capacity,
)
from css_group_core.routing import get_approved_routing_for_plan


class CSSProductionPlan(Document):
	def validate(self):
		self.validate_plan_code()
		self.validate_references()
		self.validate_shift_allocations()
		self.rebuild_plan_calculations()
		self.set_revision()
		self.set_status()
		self.validate_configuration_snapshot()

	def validate_plan_code(self):
		if not self.plan_code:
			frappe.throw(_("Plan Code is required."))
		if self.get_doc_before_save() and self.has_value_changed("plan_code"):
			frappe.throw(_("Plan Code cannot be changed after creation."))

	def validate_references(self):
		if not math.isfinite(float(self.annual_target_qty or 0)) or self.annual_target_qty <= 0:
			frappe.throw(_("The requested production target must be greater than zero."))
		calendar = frappe.get_doc("CSS Production Calendar", self.production_calendar)
		calendar.check_permission("read")
		if calendar.docstatus != 1:
			frappe.throw(_("Select a submitted CSS Production Calendar."))
		if calendar.company != self.company:
			frappe.throw(_("The calendar and plan must belong to the same Company."))
		if calendar.css_organizational_unit != self.css_organizational_unit:
			frappe.throw(_("The calendar and plan must belong to the same organizational unit."))
		if (
			getdate(self.planning_from_date) < getdate(calendar.from_date)
			or getdate(self.planning_to_date) > getdate(calendar.to_date)
		):
			frappe.throw(_("The planning dates must be within the selected production calendar."))
		if getdate(self.planning_from_date) > getdate(self.planning_to_date):
			frappe.throw(_("Planning To Date cannot be before Planning From Date."))

		bom = frappe.get_doc("BOM", self.bom)
		bom.check_permission("read")
		if bom.docstatus != 1 or not bom.is_active:
			frappe.throw(_("Select a submitted, active BOM."))
		if bom.item != self.item_code:
			frappe.throw(_("The selected BOM must produce the selected Item."))
		if bom.company and bom.company != self.company:
			frappe.throw(_("The BOM and plan must belong to the same Company."))
		if not bom.items:
			frappe.throw(_("The selected BOM has no material rows."))
		item = frappe.get_doc("Item", self.item_code)
		item.check_permission("read")
		if not item.is_stock_item or item.disabled:
			frappe.throw(_("Select an active stock Item as the Finished Product."))
		self.target_uom = item.stock_uom

		for warehouse_field in ("material_warehouse", "finished_goods_warehouse"):
			warehouse_name = self.get(warehouse_field)
			warehouse = frappe.db.get_value(
				"Warehouse",
				warehouse_name,
				["company", "is_group", "disabled"],
				as_dict=True,
			)
			if not warehouse or warehouse.company != self.company or warehouse.is_group or warehouse.disabled:
				frappe.throw(
					_("{0} must be an active, non-group Warehouse in the plan Company.").format(
						_(warehouse_field.replace("_", " ").title())
					)
				)
			frappe.has_permission("Warehouse", "read", doc=warehouse_name, throw=True)

	def validate_shift_allocations(self):
		seen = set()
		intervals_by_workstation = defaultdict(list)
		calendar = frappe.get_doc("CSS Production Calendar", self.production_calendar)
		holiday_list = (
			frappe.get_doc("Holiday List", calendar.holiday_list) if calendar.holiday_list else None
		)
		full_holidays = {
			getdate(row.holiday_date)
			for row in (holiday_list.holidays if holiday_list else [])
			if not row.weekly_off and not row.is_half_day
		}
		for row in self.shift_allocations:
			key = (row.shift_date, row.shift_pattern, row.workstation)
			if key in seen:
				frappe.throw(
					_("Duplicate schedule row for {0}, {1} and {2}.").format(
						row.shift_date, row.shift_pattern, row.workstation
					)
				)
			seen.add(key)

			shift_pattern = frappe.get_doc("CSS Production Shift Pattern", row.shift_pattern)
			shift_pattern.check_permission("read")
			capacity = frappe.get_doc("CSS Machine Capacity Profile", row.capacity_profile)
			capacity.check_permission("read")
			shift_date = getdate(row.shift_date)
			if not getdate(self.planning_from_date) <= shift_date <= getdate(self.planning_to_date):
				frappe.throw(_("Every shift allocation must be within the plan date range."))
			if shift_pattern.company != self.company or shift_pattern.css_organizational_unit != self.css_organizational_unit:
				frappe.throw(_("Shift patterns must match the plan Company and organizational unit."))
			if not shift_pattern.is_active or not shift_pattern.get(WEEKDAYS[shift_date.weekday()]):
				frappe.throw(_("Shift {0} is not active on {1}.").format(shift_pattern.shift_name, shift_date))
			if shift_date.weekday() == 6 and not calendar.include_sundays:
				frappe.throw(_("Sunday is not an operating day in the selected production calendar."))
			if shift_date in full_holidays:
				frappe.throw(_("A shift cannot be scheduled on full-day holiday {0}.").format(shift_date))
			if capacity.docstatus != 1 or not capacity.is_active:
				frappe.throw(_("Capacity profile {0} must be submitted and active.").format(capacity.name))
			if (
				capacity.company != self.company
				or capacity.css_organizational_unit != self.css_organizational_unit
				or capacity.item_code != self.item_code
				or capacity.workstation != row.workstation
			):
				frappe.throw(_("Capacity profile must match the plan Item, Workstation and organizational unit."))
			if not getdate(capacity.valid_from) <= shift_date <= getdate(capacity.valid_to):
				frappe.throw(_("Capacity profile {0} is not valid on {1}.").format(capacity.name, shift_date))
			if int(row.available_operators or 0) < 0:
				frappe.throw(_("Available operators cannot be negative."))
			intervals_by_workstation[row.workstation].append(
				(
					*get_shift_interval(
						shift_pattern.start_time,
						shift_pattern.end_time,
						shift_date,
					),
					shift_pattern.shift_name,
				)
			)

		for workstation, intervals in intervals_by_workstation.items():
			intervals.sort()
			for previous, current in zip(intervals, intervals[1:]):
				if previous[1] > current[0]:
					frappe.throw(
						_(
							"Shifts {0} and {1} overlap on Workstation {2}; machine capacity cannot be double-counted."
						).format(previous[2], current[2], workstation)
					)

	def rebuild_plan_calculations(self):
		calendar = frappe.get_doc("CSS Production Calendar", self.production_calendar)
		holiday_by_date = {}
		if calendar.holiday_list:
			holiday_list = frappe.get_doc("Holiday List", calendar.holiday_list)
			holiday_list.check_permission("read")
			for holiday in holiday_list.holidays:
				if not holiday.weekly_off:
					holiday_by_date[getdate(holiday.holiday_date)] = bool(holiday.is_half_day)

		capacities = []
		workforce_shortfalls = []
		shift_names = {}
		for row in self.shift_allocations:
			shift_pattern = frappe.get_doc("CSS Production Shift Pattern", row.shift_pattern)
			capacity = frappe.get_doc("CSS Machine Capacity Profile", row.capacity_profile)
			shift_names[row.shift_pattern] = shift_pattern.shift_name
			shift_date = getdate(row.shift_date)
			half_day_holiday = holiday_by_date.get(shift_date, False)
			hours = calculate_shift_hours(
				shift_pattern.start_time,
				shift_pattern.end_time,
				shift_pattern.break_minutes,
			)
			if half_day_holiday:
				hours /= 2
			capacity_values = calculate_shift_capacity(
				hours,
				capacity.validated_rate_per_hour,
				capacity.machine_availability_percent,
				capacity.output_per_operator_hour,
				row.available_operators,
			)
			row.shift_hours = hours
			row.machine_capacity_qty = capacity_values["machine_capacity_qty"]
			row.workforce_capacity_qty = capacity_values["workforce_capacity_qty"]
			row.effective_capacity_qty = capacity_values["effective_capacity_qty"]
			capacities.append(capacity_values["effective_capacity_qty"])
			if row.available_operators < capacity.required_operators_per_shift:
				workforce_shortfalls.append(
					{
						"shift_date": shift_date,
						"shift_name": shift_pattern.shift_name,
						"available": row.available_operators,
						"required": capacity.required_operators_per_shift,
					}
				)

		material_rows = self.get_material_constraints()
		material_capacity = calculate_material_capacity(
			self.annual_target_qty,
			[
				{
					"item_code": row["item_code"],
					"stock_uom": row["stock_uom"],
					"required_per_unit": row["required_per_unit"],
					"available_qty": row["available_qty"],
				}
				for row in material_rows
			],
		)
		equipment_capacity = sum(capacities)
		scheduled_qty = min(
			float(self.annual_target_qty),
			equipment_capacity,
			material_capacity["feasible_qty"],
		)
		allocation = allocate_shift_quantities(
			scheduled_qty,
			capacities,
		)
		for row, target, quantity in zip(
			self.shift_allocations,
			allocation["shift_targets"],
			allocation["shift_quantities"],
			strict=True,
		):
			row.target_qty = target
			row.planned_qty = quantity

		self.scheduled_qty = allocation["allocated_qty"]
		self.equipment_capacity_qty = equipment_capacity
		self.material_feasible_qty = material_capacity["feasible_qty"]
		self.target_shortfall_qty = max(float(self.annual_target_qty) - self.scheduled_qty, 0)

		self.set("material_requirements", [])
		for material in material_rows:
			self.append(
				"material_requirements",
				{
					"item_code": material["item_code"],
					"stock_uom": material["stock_uom"],
					"required_per_unit": material["required_per_unit"],
					"required_qty": material["required_qty"],
					"scheduled_required_qty": material["required_per_unit"] * self.scheduled_qty,
					"available_qty": material["available_qty"],
					"shortage_qty": material["shortage_qty"],
				},
			)

		shift_rows = [
			{
				"shift_date": getdate(row.shift_date),
				"shift_name": shift_names[row.shift_pattern],
				"target_qty": row.target_qty,
				"planned_qty": row.planned_qty,
				"period_start": getdate(row.shift_date),
				"period_end": getdate(row.shift_date),
			}
			for row in self.shift_allocations
		]
		periods = build_period_targets(shift_rows, self.annual_target_qty)
		self.set("period_targets", [])
		for period in periods:
			self.append("period_targets", period)

		self.rebuild_exceptions(material_rows, workforce_shortfalls)

	def get_material_constraints(self):
		from erpnext.manufacturing.doctype.bom.bom import get_bom_items_as_dict

		bom_items = get_bom_items_as_dict(
			self.bom,
			self.company,
			qty=1,
			fetch_exploded=1,
			include_non_stock_items=False,
			fetch_qty_in_stock_uom=True,
			ignore_permissions=False,
		)
		if not bom_items:
			frappe.throw(_("The selected BOM has no exploded stock materials to plan."))

		rows = []
		for item in bom_items.values():
			required_per_unit = float(item.get("qty") or 0)
			if required_per_unit <= 0:
				continue
			bin_data = frappe.db.get_value(
				"Bin",
				{"item_code": item.item_code, "warehouse": self.material_warehouse},
				["actual_qty", "reserved_qty"],
				as_dict=True,
			)
			available_qty = max(
				float((bin_data.actual_qty if bin_data else 0) or 0)
				- float((bin_data.reserved_qty if bin_data else 0) or 0),
				0,
			)
			required_qty = required_per_unit * float(self.annual_target_qty)
			rows.append(
				{
					"item_code": item.item_code,
					"stock_uom": item.stock_uom,
					"required_per_unit": required_per_unit,
					"required_qty": required_qty,
					"available_qty": available_qty,
					"shortage_qty": max(required_qty - available_qty, 0),
				}
			)
		return rows

	def rebuild_exceptions(self, material_rows, workforce_shortfalls):
		self.set("exceptions", [])
		if not self.shift_allocations:
			self.append(
				"exceptions",
				{
					"exception_type": "Schedule Missing",
					"severity": "Blocking",
					"details": _("Build a shift schedule before approving this plan."),
				},
			)
		if self.target_shortfall_qty > 0:
			capacity_limited = max(
				float(self.annual_target_qty) - self.equipment_capacity_qty,
				0,
			)
			material_limited = max(
				float(self.annual_target_qty) - self.material_feasible_qty,
				0,
			)
			if capacity_limited:
				self.append(
					"exceptions",
					{
						"exception_type": "Capacity Shortfall",
						"severity": "Warning",
						"details": _("Machine or workforce capacity is below the requested target by {0}.").format(
							capacity_limited
						),
					},
				)
			if material_limited:
				self.append(
					"exceptions",
					{
						"exception_type": "Material Shortage",
						"severity": "Warning",
						"details": _("Available unreserved stock cannot support the requested target by {0}.").format(
							material_limited
						),
					},
				)
		for shortfall in workforce_shortfalls:
			self.append(
				"exceptions",
				{
					"exception_type": "Workforce Shortfall",
					"severity": "Warning",
					"details": _("{0} on {1}: {2} available operator(s), {3} required.").format(
						shortfall["shift_name"],
						shortfall["shift_date"],
						shortfall["available"],
						shortfall["required"],
					),
				},
			)
		for material in material_rows:
			if material["shortage_qty"] > 0:
				self.append(
					"exceptions",
					{
						"exception_type": "Material Shortage",
						"severity": "Warning",
						"details": _("{0}: {1} required, {2} available, {3} short.").format(
							material["item_code"],
							material["required_qty"],
							material["available_qty"],
							material["shortage_qty"],
						),
					},
				)

	def set_revision(self):
		if self.amended_from:
			previous = frappe.get_doc("CSS Production Plan", self.amended_from)
			if previous.docstatus != 2:
				frappe.throw(_("A production-plan revision must amend a cancelled plan."))
			if previous.company != self.company or previous.item_code != self.item_code:
				frappe.throw(_("A production-plan revision must retain the original Company and Item."))
			self.revision = int(previous.revision or 1) + 1
		elif not self.revision:
			self.revision = 1

	def set_status(self):
		if self.docstatus == 0:
			self.status = "Draft"
		elif self.docstatus == 1:
			self.status = "Approved"

	def validate_configuration_snapshot(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		for fieldname in (
			"configuration_snapshot",
			"configuration_snapshot_hash",
			"configuration_snapshot_version",
		):
			if before.get(fieldname) != self.get(fieldname):
				frappe.throw(_("The approved production-plan configuration snapshot is immutable."))
		if not self.configuration_snapshot and not self.configuration_snapshot_hash:
			if self.docstatus == 2:
				return
			frappe.throw(
				_(
					"This approved plan predates configuration snapshots. It cannot be used for new production runs; cancel and amend it to create a revision with a verified snapshot."
				)
			)
		try:
			parse_and_verify_snapshot(
				self.configuration_snapshot, self.configuration_snapshot_hash
			)
		except ValueError as error:
			frappe.throw(_(str(error)))

	def before_submit(self):
		if not self.shift_allocations or self.scheduled_qty <= 0:
			frappe.throw(_("A positive, capacity- and material-constrained shift schedule is required."))
		if self.exceptions and not (self.exception_approval_note or "").strip():
			frappe.throw(_("Document the approval decision for the listed planning exceptions."))
		approval = get_approved_routing_for_plan(self)
		self.css_routing_approval = approval.name
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()
		self.configuration_snapshot_version = 1
		self.configuration_snapshot, self.configuration_snapshot_hash = (
			create_production_plan_snapshot(self, approval)
		)

	def on_submit(self):
		self.db_set("status", "Approved")

	def on_cancel(self):
		if self.erpnext_production_plan:
			linked_docstatus = frappe.db.get_value(
				"Production Plan",
				self.erpnext_production_plan,
				"docstatus",
			)
			if linked_docstatus is not None and linked_docstatus < 2:
				frappe.throw(_("Cancel the linked ERPNext Production Plan before cancelling this plan."))
		if self.erpnext_work_order:
			linked_docstatus = frappe.db.get_value("Work Order", self.erpnext_work_order, "docstatus")
			if linked_docstatus is not None and linked_docstatus < 2:
				frappe.throw(_("Cancel the linked ERPNext Work Order before cancelling this plan."))
		self.db_set("status", "Cancelled")


@frappe.whitelist()
def build_shift_schedule(plan_name, replace_existing=False):
	plan = frappe.get_doc("CSS Production Plan", plan_name)
	plan.check_permission("write")
	if plan.docstatus != 0:
		frappe.throw(_("Only a draft CSS Production Plan can build or replace a shift schedule."))
	if plan.shift_allocations and not frappe.utils.cint(replace_existing):
		frappe.throw(_("A schedule already exists. Confirm replacement to rebuild it."))

	calendar = frappe.get_doc("CSS Production Calendar", plan.production_calendar)
	calendar.check_permission("read")
	holiday_fractions = {}
	if calendar.holiday_list:
		holiday_list = frappe.get_doc("Holiday List", calendar.holiday_list)
		holiday_list.check_permission("read")
		for holiday in holiday_list.holidays:
			if not holiday.weekly_off:
				holiday_fractions[getdate(holiday.holiday_date)] = 0.5 if holiday.is_half_day else 1.0

	patterns = frappe.get_list(
		"CSS Production Shift Pattern",
		filters={
			"company": plan.company,
			"css_organizational_unit": plan.css_organizational_unit,
			"is_active": 1,
		},
		fields=["name", "shift_name", *WEEKDAYS],
		order_by="start_time asc",
	)
	profiles = frappe.get_list(
		"CSS Machine Capacity Profile",
		filters={
			"company": plan.company,
			"css_organizational_unit": plan.css_organizational_unit,
			"item_code": plan.item_code,
			"is_active": 1,
			"docstatus": 1,
		},
		fields=["name", "workstation", "valid_from", "valid_to"],
	)
	if not patterns:
		frappe.throw(_("Create an active CSS Production Shift Pattern for this unit before scheduling."))
	if not profiles:
		frappe.throw(_("Submit a CSS Machine Capacity Profile for this Item and unit before scheduling."))

	pattern_docs = {row.name: frappe.get_doc("CSS Production Shift Pattern", row.name) for row in patterns}
	slots = []
	missing_capacity_dates = set()
	cursor = getdate(plan.planning_from_date)
	end_date = getdate(plan.planning_to_date)
	while cursor <= end_date:
		if cursor.weekday() != 6 or calendar.include_sundays:
			holiday_fraction = holiday_fractions.get(cursor, 0)
			if holiday_fraction < 1:
				for pattern in patterns:
					pattern_doc = pattern_docs[pattern.name]
					if not pattern.get(WEEKDAYS[cursor.weekday()]):
						continue
					valid_profiles = [
						profile
						for profile in profiles
						if getdate(profile.valid_from) <= cursor <= getdate(profile.valid_to)
					]
					if not valid_profiles:
						missing_capacity_dates.add(cursor)
						continue
					for profile in valid_profiles:
						slots.append(
							{
								"shift_date": cursor,
								"shift_pattern": pattern.name,
								"workstation": profile.workstation,
								"capacity_profile": profile.name,
								"available_operators": pattern_doc.default_available_operators,
							}
						)
		cursor += timedelta(days=1)

	if missing_capacity_dates:
		dates = ", ".join(str(value) for value in sorted(missing_capacity_dates)[:10])
		frappe.throw(
			_("No submitted Item capacity profile covers scheduled shift dates: {0}.").format(dates)
		)
	if not slots:
		frappe.throw(_("No eligible shift and capacity-profile combinations exist in this planning period."))

	plan.set("shift_allocations", [])
	for slot in slots:
		plan.append("shift_allocations", slot)
	plan.save()
	return {
		"plan_name": plan.name,
		"shift_count": len(slots),
		"scheduled_qty": plan.scheduled_qty,
		"target_shortfall_qty": plan.target_shortfall_qty,
		"exception_count": len(plan.exceptions),
	}


@frappe.whitelist()
def create_erpnext_production_plan(plan_name):
	plan = frappe.get_doc("CSS Production Plan", plan_name)
	plan.check_permission("read")
	if plan.docstatus != 1:
		frappe.throw(_("Approve the CSS Production Plan before generating an ERPNext Production Plan."))
	try:
		parse_and_verify_snapshot(plan.configuration_snapshot, plan.configuration_snapshot_hash)
	except ValueError as error:
		frappe.throw(_(str(error)))
	if plan.erpnext_production_plan:
		if frappe.db.exists("Production Plan", plan.erpnext_production_plan):
			frappe.get_doc("Production Plan", plan.erpnext_production_plan).check_permission("read")
			return plan.erpnext_production_plan
		frappe.throw(_("The linked ERPNext Production Plan is missing; resolve the link before retrying."))
	frappe.has_permission("Production Plan", "create", throw=True)
	if plan.scheduled_qty <= 0:
		frappe.throw(_("The approved plan has no executable scheduled quantity."))

	start_date = min(getdate(row.shift_date) for row in plan.shift_allocations if row.planned_qty > 0)
	production_plan = frappe.new_doc("Production Plan")
	production_plan.company = plan.company
	production_plan.posting_date = nowdate()
	production_plan.from_date = plan.planning_from_date
	production_plan.to_date = plan.planning_to_date
	production_plan.for_warehouse = plan.finished_goods_warehouse
	production_plan.css_organizational_unit = plan.css_organizational_unit
	production_plan.css_production_plan = plan.name
	production_plan.append(
		"po_items",
		{
			"item_code": plan.item_code,
			"bom_no": plan.bom,
			"planned_qty": plan.scheduled_qty,
			"stock_uom": frappe.db.get_value("Item", plan.item_code, "stock_uom"),
			"warehouse": plan.finished_goods_warehouse,
			"planned_start_date": datetime.combine(start_date, datetime.min.time()),
		},
	)
	production_plan.insert()
	plan.db_set("erpnext_production_plan", production_plan.name)
	return production_plan.name


@frappe.whitelist()
def create_draft_work_order(plan_name):
	plan = frappe.get_doc("CSS Production Plan", plan_name)
	plan.check_permission("read")
	if plan.docstatus != 1:
		frappe.throw(_("Approve the CSS Production Plan before generating a Work Order."))
	try:
		snapshot = parse_and_verify_snapshot(
			plan.configuration_snapshot, plan.configuration_snapshot_hash
		)
	except ValueError as error:
		frappe.throw(_(str(error)))
	if not plan.erpnext_production_plan:
		frappe.throw(_("Create and review the linked ERPNext Production Plan first."))
	if plan.erpnext_work_order:
		if frappe.db.exists("Work Order", plan.erpnext_work_order):
			work_order = frappe.get_doc("Work Order", plan.erpnext_work_order)
			work_order.check_permission("read")
			if work_order.css_routing_approval != plan.css_routing_approval:
				frappe.throw(_("The linked Work Order does not retain the approved Routing reference."))
			return plan.erpnext_work_order
		frappe.throw(_("The linked ERPNext Work Order is missing; resolve the link before retrying."))

	approval = get_approved_routing_for_plan(plan)
	if plan.css_routing_approval != approval.name:
		frappe.throw(_("The approved Routing changed; amend and reapprove the CSS Production Plan."))

	frappe.has_permission("Work Order", "create", throw=True)
	production_plan = frappe.get_doc("Production Plan", plan.erpnext_production_plan)
	production_plan.check_permission("read")
	if production_plan.docstatus != 1 or production_plan.status in ("Closed", "Completed"):
		frappe.throw(_("Submit and keep the linked ERPNext Production Plan open before creating a Work Order."))
	if (
		production_plan.company != plan.company
		or production_plan.css_organizational_unit != plan.css_organizational_unit
		or production_plan.css_production_plan != plan.name
	):
		frappe.throw(_("The ERPNext Production Plan no longer matches the approved CSS plan."))

	plan_rows = [
		row
		for row in production_plan.po_items
		if row.item_code == plan.item_code and row.bom_no == plan.bom
	]
	if len(plan_rows) != 1 or abs(float(plan_rows[0].planned_qty) - float(plan.scheduled_qty)) > 0.000001:
		frappe.throw(_("The linked ERPNext Production Plan quantity or BOM differs from the approved CSS plan."))

	wip_warehouse = snapshot["company"]["data"].get("default_wip_warehouse")
	if not wip_warehouse:
		frappe.throw(
			_(
				"The approved configuration snapshot has no default Work-in-Progress Warehouse. "
				"Set it and amend/reapprove the CSS Production Plan."
			)
		)
	warehouse = frappe.db.get_value(
		"Warehouse",
		wip_warehouse,
		["company", "is_group", "disabled"],
		as_dict=True,
	)
	if not warehouse or warehouse.company != plan.company or warehouse.is_group or warehouse.disabled:
		frappe.throw(_("The Company's default Work-in-Progress Warehouse is invalid."))

	scheduled_rows = [row for row in plan.shift_allocations if row.planned_qty > 0]
	if not scheduled_rows:
		frappe.throw(_("The approved CSS plan has no executable shift allocations."))
	shift_bounds = []
	for row in scheduled_rows:
		pattern = frappe.get_doc("CSS Production Shift Pattern", row.shift_pattern)
		shift_date = getdate(row.shift_date)
		start_time = get_time(pattern.start_time)
		end_time = get_time(pattern.end_time)
		start = datetime.combine(shift_date, start_time or time.min)
		end = datetime.combine(shift_date, end_time or time.min)
		if end <= start:
			end += timedelta(days=1)
		shift_bounds.append((start, end))

	work_order = frappe.new_doc("Work Order")
	work_order.company = plan.company
	work_order.css_organizational_unit = plan.css_organizational_unit
	work_order.css_production_plan = plan.name
	work_order.production_item = plan.item_code
	work_order.bom_no = plan.bom
	work_order.css_routing_approval = approval.name
	work_order.qty = plan.scheduled_qty
	work_order.production_plan = production_plan.name
	work_order.production_plan_item = plan_rows[0].name
	work_order.source_warehouse = plan.material_warehouse
	work_order.wip_warehouse = wip_warehouse
	work_order.fg_warehouse = plan.finished_goods_warehouse
	work_order.reserve_stock = 0
	work_order.planned_start_date = min(start for start, _ in shift_bounds)
	work_order.planned_end_date = max(end for _, end in shift_bounds)
	work_order.set_work_order_operations()
	work_order.set_required_items()
	work_order.insert()
	plan.db_set("erpnext_work_order", work_order.name)
	return work_order.name


@frappe.whitelist()
def get_plan_variance(plan_name):
	plan = frappe.get_doc("CSS Production Plan", plan_name)
	plan.check_permission("read")
	if not plan.erpnext_production_plan:
		return {
			"status": "No ERPNext Production Plan generated",
			"target_qty": plan.annual_target_qty,
			"scheduled_qty": plan.scheduled_qty,
			"actual_qty": None,
			"target_variance_qty": None,
		}

	production_plan = frappe.get_doc("Production Plan", plan.erpnext_production_plan)
	production_plan.check_permission("read")
	actual_qty = float(production_plan.total_produced_qty or 0)
	return {
		"status": production_plan.status,
		"target_qty": plan.annual_target_qty,
		"scheduled_qty": plan.scheduled_qty,
		"actual_qty": actual_qty,
		"target_variance_qty": float(plan.annual_target_qty) - actual_qty,
		"schedule_variance_qty": float(plan.scheduled_qty) - actual_qty,
		"erpnext_production_plan": production_plan.name,
	}
