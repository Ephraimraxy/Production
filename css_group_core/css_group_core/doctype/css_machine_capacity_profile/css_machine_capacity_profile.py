import math

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from css_group_core.capacity import validate_capacity_ladder


class CSSMachineCapacityProfile(Document):
	def validate(self):
		self.validate_capacity()
		self.validate_ladder()
		self.validate_dates()
		self.validate_workstation_scope()
		self.validate_no_overlap()

	def validate_capacity(self):
		if not math.isfinite(float(self.validated_rate_per_hour or 0)) or self.validated_rate_per_hour <= 0:
			frappe.throw(_("Validated output per hour must be greater than zero."))
		if (
			not math.isfinite(float(self.output_per_operator_hour or 0))
			or self.output_per_operator_hour <= 0
		):
			frappe.throw(_("Output per operator hour must be greater than zero."))
		if (
			not math.isfinite(float(self.machine_availability_percent or 0))
			or not 0 < self.machine_availability_percent <= 100
		):
			frappe.throw(_("Machine availability must be greater than zero and at most 100 percent."))
		if int(self.required_operators_per_shift or 0) < 1:
			frappe.throw(_("At least one required operator must be specified per shift."))
		if not self.source_evidence:
			frappe.throw(_("Attach evidence for the validated capacity profile."))

	def validate_ladder(self):
		try:
			validate_capacity_ladder(
				self.nameplate_rate_per_hour, self.validated_rate_per_hour, self.realistic_rate_per_hour
			)
		except ValueError as error:
			frappe.throw(_(str(error)))
		hours = self.achievable_hours_per_day
		if hours is not None and not 0 <= float(hours) <= 24:
			frappe.throw(_("Achievable running hours per day must be between 0 and 24."))

	def validate_dates(self):
		if getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("Valid To cannot be before Valid From."))

	def validate_workstation_scope(self):
		workstation_doc = frappe.get_doc("Workstation", self.workstation)
		workstation_doc.check_permission("read")
		if not workstation_doc:
			frappe.throw(_("Select an existing Workstation."))
		if workstation_doc.css_organizational_unit != self.css_organizational_unit:
			frappe.throw(_("The capacity profile unit must match the Workstation unit."))
		if workstation_doc.disabled:
			frappe.throw(_("A disabled Workstation cannot have an active capacity profile."))

	def validate_no_overlap(self):
		profiles = frappe.get_all(
			"CSS Machine Capacity Profile",
			filters={
				"workstation": self.workstation,
				"item_code": self.item_code,
				"is_active": 1,
				"docstatus": ["<", 2],
			},
			fields=["name", "valid_from", "valid_to"],
			ignore_permissions=True,
		)
		for profile in profiles:
			if profile.name == self.name:
				continue
			if getdate(profile.valid_from) <= getdate(self.valid_to) and getdate(
				profile.valid_to
			) >= getdate(self.valid_from):
				frappe.throw(
					_("Capacity profile {0} overlaps this Workstation and Item validity period.").format(
						profile.name
					)
				)
