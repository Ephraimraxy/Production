import frappe
from frappe import _
from frappe.model.document import Document


class CSSApprovalRequest(Document):
	def before_insert(self):
		if not self.flags.from_approval_service:
			frappe.throw(_("Create approval requests through the CSS approval action."))
		if self.requester != frappe.session.user:
			frappe.throw(_("The approval requester must be the current user."))
		if self.status != "Pending":
			frappe.throw(_("A new approval request must start as Pending."))

	def validate(self):
		before = self.get_doc_before_save()
		if not before:
			return
		if not self.flags.from_approval_service:
			frappe.throw(_("Approval request state is managed by the CSS approval service."))
		immutable_fields = (
			"reference_doctype",
			"reference_name",
			"workflow_rule",
			"company",
			"css_organizational_unit",
			"requester",
			"source_owner",
			"source_modified",
			"approval_role",
			"primary_approver",
			"escalation_role",
			"escalation_approver",
			"requested_on",
			"due_on",
		)
		if any(before.get(field) != self.get(field) for field in immutable_fields):
			frappe.throw(_("The original approval request and its policy snapshot are immutable."))
		if self.status == "Escalated":
			if before.status != "Pending":
				frappe.throw(_("Only a pending request can be escalated."))
		elif self.status in ("Approved", "Rejected"):
			if before.status not in ("Pending", "Escalated"):
				frappe.throw(_("Only a pending or escalated request can be decided."))
			if not self.decision_by or not self.decision_on or not (self.decision_note or "").strip():
				frappe.throw(_("A decision requires an actor, timestamp, and reason."))
		else:
			frappe.throw(_("Approval requests may only be escalated, approved, or rejected by the service."))
