from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from css_group_core.quality import get_all_permitted_rows
from css_group_core.organizational_unit_types import is_root_unit_type


def evaluate_food_safety_measurement(value, minimum, maximum):
	if value is None:
		raise ValueError("A measured value is required.")

	try:
		measured = Decimal(str(value))
		lower = Decimal(str(minimum)) if minimum is not None else None
		upper = Decimal(str(maximum)) if maximum is not None else None
	except (InvalidOperation, TypeError, ValueError):
		raise ValueError("Measurement and limits must be valid numbers.") from None

	if not measured.is_finite() or (lower is not None and not lower.is_finite()) or (
		upper is not None and not upper.is_finite()
	):
		raise ValueError("Measurement and limits must be finite numbers.")
	if lower is None and upper is None:
		raise ValueError("At least one approved numerical limit is required.")
	if lower is not None and upper is not None and lower > upper:
		raise ValueError("Minimum limit cannot exceed maximum limit.")

	return (lower is None or measured >= lower) and (upper is None or measured <= upper)


class CSSFoodSafetyControlPoint(Document):
	def validate(self):
		self.validate_dates()
		self.validate_limits()
		self.validate_company_unit()
		self.validate_no_overlap()
		self.validate_submitted_immutability()
		self.set_status()

	def validate_dates(self):
		if getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("Valid To cannot be before Valid From."))

	def validate_limits(self):
		has_numeric_limit = self.minimum_limit is not None or self.maximum_limit is not None
		has_qualitative_limit = bool((self.qualitative_limit or "").strip())
		if has_numeric_limit == has_qualitative_limit:
			frappe.throw(
				_(
					"Provide either numerical limits with a unit, or qualitative acceptance criteria, but not both."
				)
			)

		if has_numeric_limit:
			if not self.unit_of_measure:
				frappe.throw(_("Select the unit of measure for numerical limits."))
			if (
				self.minimum_limit is not None
				and self.maximum_limit is not None
				and self.minimum_limit > self.maximum_limit
			):
				frappe.throw(_("Minimum Limit cannot exceed Maximum Limit."))
		elif self.unit_of_measure:
			frappe.throw(_("A unit of measure is only valid for numerical limits."))

	def validate_company_unit(self):
		unit = frappe.db.get_value(
			"CSS Organizational Unit",
			self.css_organizational_unit,
			["company", "unit_type", "is_active"],
			as_dict=True,
		)
		if not unit or is_root_unit_type(unit.unit_type) or not unit.company or not unit.is_active:
			frappe.throw(_("Select an active, company-linked production unit."))
		if unit.company != self.company:
			frappe.throw(_("The control point Company must match its organizational unit."))

		if self.item_code:
			item = frappe.get_doc("Item", self.item_code)
			item.check_permission("read")
			if item.disabled:
				frappe.throw(_("A disabled Item cannot be assigned to a Food Safety Control Point."))

		if self.operation:
			operation = frappe.get_doc("Operation", self.operation)
			operation.check_permission("read")

	def validate_no_overlap(self):
		points = get_all_permitted_rows(
			"CSS Food Safety Control Point",
			{
				"company": self.company,
				"css_organizational_unit": self.css_organizational_unit,
				"process_step": self.process_step,
				"operation": self.operation,
				"item_code": self.item_code,
				"docstatus": 1,
			},
			["name", "valid_from", "valid_to"],
		)
		for point in points:
			if point.name == self.name:
				continue
			if getdate(point.valid_from) <= getdate(self.valid_to) and getdate(
				point.valid_to
			) >= getdate(self.valid_from):
				frappe.throw(
					_("Food Safety Control Point {0} overlaps this effective period.").format(
						point.name
					)
				)

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"control_point_code",
			"company",
			"css_organizational_unit",
			"process_step",
			"operation",
			"item_code",
			"hazard_type",
			"hazard_description",
			"control_measure",
			"is_critical_control_point",
			"minimum_limit",
			"maximum_limit",
			"unit_of_measure",
			"qualitative_limit",
			"monitoring_method",
			"monitoring_frequency",
			"corrective_action_instructions",
			"valid_from",
			"valid_to",
			"source_evidence",
			"approval_decision",
			"approved_by",
			"approved_on",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(
				_("A submitted Food Safety Control Point is immutable; amend it instead.")
			)

	def before_submit(self):
		if not self.source_evidence:
			frappe.throw(_("Attach the approved hazard analysis or control procedure."))
		if not (self.approval_decision or "").strip():
			frappe.throw(_("Record the Food Safety Control Point approval decision."))
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()

	def before_cancel(self):
		monitoring = frappe.db.exists(
			"CSS Food Safety Monitoring",
			{"control_point": self.name, "docstatus": ["<", 2]},
		)
		if monitoring:
			frappe.throw(
				_("Cancel linked Food Safety Monitoring records before cancelling this Control Point.")
			)

	def set_status(self):
		self.status = {0: "Draft", 1: "Approved", 2: "Cancelled"}.get(
			self.docstatus, "Draft"
		)

	def on_submit(self):
		self.db_set("status", "Approved")

	def on_cancel(self):
		self.db_set("status", "Cancelled")


class CSSFoodSafetyMonitoring(Document):
	def validate(self):
		point = self.validate_control_point()
		self.validate_context(point)
		self.evaluate_outcome(point)
		self.validate_corrective_action()
		self.validate_submitted_immutability()

	def validate_control_point(self):
		point = frappe.get_doc("CSS Food Safety Control Point", self.control_point)
		point.check_permission("read")
		if point.docstatus != 1:
			frappe.throw(_("Only an approved Food Safety Control Point can be monitored."))
		if not getdate(point.valid_from) <= getdate(self.observed_at) <= getdate(point.valid_to):
			frappe.throw(_("The Food Safety Control Point is not effective at the observation time."))
		if (
			point.company != self.company
			or point.css_organizational_unit != self.css_organizational_unit
		):
			frappe.throw(_("Monitoring and Control Point must belong to the same Company and unit."))
		return point

	def validate_context(self, point):
		if self.batch_no:
			batch = frappe.get_doc("Batch", self.batch_no)
			batch.check_permission("read")
			if self.item_code and batch.item != self.item_code:
				frappe.throw(_("The monitored Batch must belong to the selected Item."))
			self.item_code = self.item_code or batch.item

		if self.quality_inspection:
			inspection = frappe.get_doc("Quality Inspection", self.quality_inspection)
			inspection.check_permission("read")
			if inspection.docstatus != 1:
				frappe.throw(_("Link only a submitted Quality Inspection."))
			if self.item_code and inspection.item_code != self.item_code:
				frappe.throw(_("The Quality Inspection Item does not match the monitoring record."))
			if self.batch_no and inspection.batch_no != self.batch_no:
				frappe.throw(_("The Quality Inspection Batch does not match the monitoring record."))
			self.item_code = self.item_code or inspection.item_code
			self.batch_no = self.batch_no or inspection.batch_no

		if point.item_code and self.item_code != point.item_code:
			frappe.throw(_("The monitored Item does not match the Control Point."))

		if self.manufacturing_run:
			run = frappe.get_doc("CSS Manufacturing Run", self.manufacturing_run)
			run.check_permission("read")
			if run.docstatus != 1:
				frappe.throw(_("Link only a submitted Manufacturing Run."))
			if (
				run.company != self.company
				or run.css_organizational_unit != self.css_organizational_unit
			):
				frappe.throw(_("The Manufacturing Run must belong to the same Company and unit."))
			work_order = frappe.get_doc("Work Order", run.work_order)
			work_order.check_permission("read")
			if point.item_code and work_order.production_item != point.item_code:
				frappe.throw(_("The Manufacturing Run Item does not match the Control Point."))
			if self.item_code and work_order.production_item != self.item_code:
				frappe.throw(_("The Manufacturing Run Item does not match the monitoring Item."))
			self.item_code = self.item_code or work_order.production_item

		if not self.item_code and point.item_code:
			self.item_code = point.item_code
		if point.is_critical_control_point and not self.batch_no:
			frappe.throw(_("A critical control point observation requires a traceable Batch."))

	def evaluate_outcome(self, point):
		numeric_mode = point.minimum_limit is not None or point.maximum_limit is not None
		if numeric_mode:
			if self.measured_value is None:
				frappe.throw(_("Enter the measured value for this control point."))
			if self.unit_of_measure != point.unit_of_measure:
				frappe.throw(_("The monitoring unit must match the approved Control Point unit."))
			try:
				within_limits = evaluate_food_safety_measurement(
					self.measured_value, point.minimum_limit, point.maximum_limit
				)
			except ValueError as error:
				frappe.throw(_(str(error)))
			self.qualitative_result = None
			self.outcome = "Within Limits" if within_limits else "Deviation"
		else:
			if self.measured_value is not None or self.unit_of_measure:
				frappe.throw(_("This Control Point requires a qualitative result, not a measurement."))
			if self.qualitative_result not in ("Conforms", "Deviation"):
				frappe.throw(_("Select Conforms or Deviation for the qualitative result."))
			self.outcome = (
				"Within Limits" if self.qualitative_result == "Conforms" else "Deviation"
			)

		if not (self.observation or "").strip():
			frappe.throw(_("Record the monitoring observation."))
		if not self.source_evidence:
			frappe.throw(_("Attach evidence for this monitoring observation."))

	def validate_corrective_action(self, require_action=False):
		if self.outcome == "Deviation":
			if not self.quality_action:
				if require_action:
					frappe.throw(_("A deviation requires a linked Quality Action for corrective action."))
				return
			action = frappe.get_doc("Quality Action", self.quality_action)
			action.check_permission("read")
			if action.css_food_safety_monitoring != self.name:
				frappe.throw(
					_("The Quality Action must link back to this Food Safety Monitoring record.")
				)
			if action.css_organizational_unit != self.css_organizational_unit:
				frappe.throw(_("The Quality Action must belong to the same organizational unit."))
		elif self.quality_action:
			frappe.throw(_("A Quality Action can be linked only when a deviation is recorded."))

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"control_point",
			"company",
			"css_organizational_unit",
			"observed_at",
			"item_code",
			"batch_no",
			"manufacturing_run",
			"quality_inspection",
			"measured_value",
			"unit_of_measure",
			"qualitative_result",
			"observation",
			"outcome",
			"source_evidence",
			"quality_action",
			"monitored_by",
			"submitted_by",
			"submitted_on",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(_("Submitted Food Safety Monitoring records are immutable."))

	def before_submit(self):
		self.monitored_by = frappe.session.user
		self.submitted_by = frappe.session.user
		self.submitted_on = now_datetime()
		self.validate_corrective_action(require_action=True)

	def before_cancel(self):
		frappe.throw(_("Submitted Food Safety Monitoring records cannot be cancelled."))
