import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class CSSSubstitutionApproval(Document):
	def validate(self):
		if self.item == self.substitute_item:
			frappe.throw(_("The substitute must be a different material."))
		if not self.ratio or self.ratio <= 0:
			frappe.throw(_("Substitute quantity per 1 original must be greater than zero."))
		if getdate(self.valid_to) < getdate(self.valid_from):
			frappe.throw(_("Valid To cannot be before Valid From."))
		overlap = frappe.db.sql(
			"""select name from `tabCSS Substitution Approval`
			where docstatus = 1 and company = %s and item = %s and substitute_item = %s
			and name != %s and valid_from <= %s and valid_to >= %s""",
			(self.company, self.item, self.substitute_item, self.name or "", self.valid_to, self.valid_from),
		)
		if overlap:
			frappe.throw(_("An approval for this substitute already covers these dates: {0}").format(overlap[0][0]))

	def before_submit(self):
		if self.approved_by == self.owner:
			frappe.throw(_("The approver must be a different person from the one who prepared it."))


def get_approvals(company, item, on_date):
	return frappe.get_all(
		"CSS Substitution Approval",
		filters={"docstatus": 1, "company": company, "item": item},
		fields=["item", "substitute_item", "ratio", "valid_from", "valid_to"],
		ignore_permissions=True,
	)
