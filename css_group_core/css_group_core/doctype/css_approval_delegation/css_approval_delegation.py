import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from css_group_core.approvals import _has_role_and_scope


class CSSApprovalDelegation(Document):
	def validate(self):
		self.validate_users_and_scope()
		self.validate_effective_period()
		self.validate_no_overlap()
		self.validate_submitted_immutability()
		self.set_status()

	def validate_users_and_scope(self):
		before = self.get_doc_before_save()
		if self.delegator == self.delegate:
			frappe.throw(_("The delegator and delegate must be different users."))
		if not (self.company or self.css_organizational_unit):
			frappe.throw(_("Limit a delegation to a Company or organizational unit."))
		if before and before.docstatus == 1:
			return
		if self.css_organizational_unit:
			unit = frappe.db.get_value(
				"CSS Organizational Unit",
				self.css_organizational_unit,
				["company", "is_active"],
				as_dict=True,
			)
			if not unit or not unit.is_active or not unit.company:
				frappe.throw(_("Select an active, company-linked organizational unit."))
			if self.company and self.company != unit.company:
				frappe.throw(_("The delegation Company must match its organizational unit."))
			self.company = unit.company

		for user in (self.delegator, self.delegate):
			if not _has_role_and_scope(
				user, self.approval_role, self.company, self.css_organizational_unit
			):
				frappe.throw(
					_("Both users must be enabled, hold {0}, and have access to the delegation scope.").format(
						self.approval_role
					)
				)
		if not (self.reason or "").strip():
			frappe.throw(_("Record the reason for this approval delegation."))

	def validate_effective_period(self):
		if getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("Valid To cannot be before Valid From."))

	def validate_no_overlap(self):
		delegations = frappe.get_all(
			"CSS Approval Delegation",
			filters={
				"delegator": self.delegator,
				"approval_role": self.approval_role,
				"docstatus": 1,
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
		for delegation in delegations:
			if delegation.name == self.name:
				continue
			if (
				delegation.company == self.company
				and delegation.css_organizational_unit == self.css_organizational_unit
				and getdate(delegation.valid_from) <= getdate(self.valid_to)
				and getdate(delegation.valid_to) >= getdate(self.valid_from)
			):
				frappe.throw(
					_("Delegation {0} overlaps this approver, role, scope, and effective period.").format(
						delegation.name
					)
				)

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"delegation_code",
			"delegator",
			"delegate",
			"approval_role",
			"company",
			"css_organizational_unit",
			"valid_from",
			"valid_to",
			"reason",
			"authorized_by",
			"authorized_on",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(_("A submitted Approval Delegation is immutable; amend it instead."))

	def before_submit(self):
		self._require_policy_manager()
		self.authorized_by = frappe.session.user
		self.authorized_on = frappe.utils.now_datetime()

	def before_cancel(self):
		self._require_policy_manager()
		pending = frappe.db.exists(
			"CSS Approval Request",
			{"delegation": self.name, "status": ["in", ["Pending", "Escalated"]]},
		)
		if pending:
			frappe.throw(
				_("Resolve approval request {0} before cancelling this delegation.").format(pending)
			)

	def _require_policy_manager(self):
		if frappe.session.user == "Administrator":
			return
		if "System Manager" not in frappe.get_roles() and "CSS Core Manager" not in frappe.get_roles():
			frappe.throw(_("Only a CSS Core Manager or System Manager may authorize a delegation."))
		if self.owner == frappe.session.user:
			frappe.throw(_("A different authorized manager must authorize this delegation."))

	def set_status(self):
		self.status = {0: "Draft", 1: "Active", 2: "Cancelled"}.get(self.docstatus, "Draft")

	def on_submit(self):
		self.db_set("status", "Active")

	def on_cancel(self):
		self.db_set("status", "Cancelled")
