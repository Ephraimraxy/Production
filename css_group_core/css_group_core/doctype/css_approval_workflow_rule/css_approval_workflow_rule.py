import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from css_group_core.approvals import APPROVAL_DOCTYPES


class CSSApprovalWorkflowRule(Document):
	def validate(self):
		self.validate_reference_doctype()
		self.validate_scope()
		self.validate_effective_period()
		self.validate_escalation()
		self.validate_no_overlap()
		self.validate_submitted_immutability()
		self.set_status()

	def validate_reference_doctype(self):
		if self.reference_doctype not in APPROVAL_DOCTYPES:
			frappe.throw(_("Select a supported CSS approval document type."))

	def validate_scope(self):
		before = self.get_doc_before_save()
		if before and before.docstatus == 1:
			return
		if not self.css_organizational_unit:
			return
		unit = frappe.db.get_value(
			"CSS Organizational Unit",
			self.css_organizational_unit,
			["company", "is_active", "unit_type"],
			as_dict=True,
		)
		if not unit or not unit.is_active or not unit.company:
			frappe.throw(_("Select an active, company-linked organizational unit."))
		if self.company and self.company != unit.company:
			frappe.throw(_("The rule Company must match its organizational unit."))
		self.company = unit.company

	def validate_effective_period(self):
		if getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("Valid To cannot be before Valid From."))

	def validate_escalation(self):
		hours = int(self.escalation_after_hours or 0)
		if hours < 0:
			frappe.throw(_("Escalation hours cannot be negative."))
		if bool(hours) != bool(self.escalation_role):
			frappe.throw(
				_("Set both an escalation role and a positive escalation delay, or leave both blank.")
			)

	def validate_no_overlap(self):
		rules = frappe.get_all(
			"CSS Approval Workflow Rule",
			filters={
				"reference_doctype": self.reference_doctype,
				"docstatus": ["<", 2],
			},
			fields=[
				"name",
				"company",
				"css_organizational_unit",
				"valid_from",
				"valid_to",
			],
			ignore_permissions=True,
		)
		for rule in rules:
			if rule.name == self.name:
				continue
			if (
				rule.company == self.company
				and rule.css_organizational_unit == self.css_organizational_unit
				and getdate(rule.valid_from) <= getdate(self.valid_to)
				and getdate(rule.valid_to) >= getdate(self.valid_from)
			):
				frappe.throw(
					_("Approval Rule {0} overlaps this document, Company, unit, and effective period.").format(
						rule.name
					)
				)

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"rule_code",
			"reference_doctype",
			"company",
			"css_organizational_unit",
			"approval_role",
			"escalation_role",
			"escalation_after_hours",
			"valid_from",
			"valid_to",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(_("A submitted Approval Rule is immutable; amend it instead."))

	def before_submit(self):
		self._require_policy_manager()

	def before_cancel(self):
		self._require_policy_manager()

	def _require_policy_manager(self):
		if frappe.session.user == "Administrator":
			return
		if "System Manager" not in frappe.get_roles() and "CSS Core Manager" not in frappe.get_roles():
			frappe.throw(_("Only a CSS Core Manager or System Manager may activate or cancel a rule."))
		if self.owner == frappe.session.user:
			frappe.throw(_("A different authorized manager must activate or cancel this rule."))

	def set_status(self):
		self.status = {0: "Draft", 1: "Active", 2: "Cancelled"}.get(self.docstatus, "Draft")

	def on_submit(self):
		self.db_set("status", "Active")

	def on_cancel(self):
		self.db_set("status", "Cancelled")
