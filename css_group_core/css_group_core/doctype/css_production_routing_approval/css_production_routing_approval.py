import math

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime

from css_group_core.organizational_unit_types import is_root_unit_type


class CSSProductionRoutingApproval(Document):
	def validate(self):
		self.validate_dates()
		self.validate_routing()
		self.validate_no_overlap()
		self.validate_submitted_immutability()
		self.set_status()

	def validate_dates(self):
		if getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("Valid To cannot be before Valid From."))

	def validate_routing(self):
		routing = frappe.get_doc("Routing", self.routing)
		routing.check_permission("read")
		if routing.disabled:
			frappe.throw(_("A disabled ERPNext Routing cannot be approved."))
		if not routing.operations:
			frappe.throw(_("Add approved Operation rows to the ERPNext Routing first."))

		unit = frappe.db.get_value(
			"CSS Organizational Unit",
			self.css_organizational_unit,
			["company", "unit_type", "is_active"],
			as_dict=True,
		)
		if not unit or is_root_unit_type(unit.unit_type) or not unit.company:
			frappe.throw(_("Select an active, company-linked production unit."))
		if unit.company != self.company:
			frappe.throw(_("The approval Company must match the production unit."))
		if not unit.is_active:
			frappe.throw(_("An inactive production unit cannot approve a Routing."))
		if routing.css_organizational_unit != self.css_organizational_unit:
			frappe.throw(_("The Routing and approval must use the same production unit."))

		seen_sequences = set()
		for row in routing.operations:
			if not row.operation or not row.workstation:
				frappe.throw(_("Every Routing step requires an Operation and explicit Workstation."))
			try:
				sequence_id = float(row.sequence_id)
			except (TypeError, ValueError):
				frappe.throw(_("Every Routing step requires a valid sequence number."))
			if not math.isfinite(sequence_id) or not sequence_id.is_integer() or sequence_id < 0:
				frappe.throw(_("Every Routing step requires a non-negative sequence number."))
			if sequence_id in seen_sequences:
				frappe.throw(_("Every Routing step must have a unique sequence number."))
			seen_sequences.add(sequence_id)
			try:
				time_in_mins = float(row.time_in_mins or 0)
				batch_size = float(row.batch_size or 0)
			except (TypeError, ValueError):
				frappe.throw(_("Every Routing step requires valid operation time and batch size values."))
			if not math.isfinite(time_in_mins) or time_in_mins <= 0:
				frappe.throw(_("Every Routing step requires a positive, finite operation time."))
			if not math.isfinite(batch_size) or batch_size <= 0:
				frappe.throw(_("Every Routing step requires a positive batch size."))

			operation = frappe.get_doc("Operation", row.operation)
			operation.check_permission("read")
			workstation = frappe.get_doc("Workstation", row.workstation)
			workstation.check_permission("read")
			if workstation.disabled:
				frappe.throw(_("Disabled Workstation {0} cannot be used in a Routing.").format(
					workstation.name
				))
			if workstation.css_organizational_unit != self.css_organizational_unit:
				frappe.throw(
					_("Workstation {0} must belong to the approved production unit.").format(
						workstation.name
					)
				)
			if row.workstation_type and row.workstation_type != workstation.workstation_type:
				frappe.throw(
					_("Workstation {0} does not match the Workstation Type on its Routing step.").format(
						workstation.name
					)
				)

	def validate_no_overlap(self):
		approvals = frappe.get_all(
			"CSS Production Routing Approval",
			filters={
				"routing": self.routing,
				"company": self.company,
				"css_organizational_unit": self.css_organizational_unit,
				"docstatus": ["<", 2],
			},
			fields=["name", "valid_from", "valid_to"],
		)
		for approval in approvals:
			if approval.name == self.name:
				continue
			if getdate(approval.valid_from) <= getdate(self.valid_to) and getdate(
				approval.valid_to
			) >= getdate(self.valid_from):
				frappe.throw(
					_("Routing Approval {0} overlaps this effective period.").format(approval.name)
				)

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"approval_code",
			"routing",
			"company",
			"css_organizational_unit",
			"valid_from",
			"valid_to",
			"source_evidence",
			"approval_notes",
			"approved_by",
			"approved_on",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(_("A submitted Routing Approval is immutable; amend it instead."))

	def before_submit(self):
		if not self.source_evidence:
			frappe.throw(_("Attach evidence supporting this Routing Approval."))
		if not (self.approval_notes or "").strip():
			frappe.throw(_("Record the approver's decision before submitting this Routing Approval."))
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()

	def set_status(self):
		self.status = {0: "Draft", 1: "Approved", 2: "Cancelled"}.get(self.docstatus, "Draft")

	def on_submit(self):
		self.db_set("status", "Approved")

	def before_cancel(self):
		plan = frappe.db.exists(
			"CSS Production Plan",
			{"css_routing_approval": self.name, "docstatus": ["<", 2]},
		)
		if plan:
			frappe.throw(
				_("Cancel linked CSS Production Plan {0} before cancelling this approval.").format(plan)
			)

	def on_cancel(self):
		self.db_set("status", "Cancelled")
