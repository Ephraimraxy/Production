import frappe
from frappe import _
from frappe.model.document import Document


class CSSOrganizationalUnitAccess(Document):
	def validate(self):
		duplicate = frappe.db.exists(
			"CSS Organizational Unit Access",
			{
				"user": self.user,
				"css_organizational_unit": self.css_organizational_unit,
				"name": ["!=", self.name],
			},
		)
		if duplicate:
			frappe.throw(
				_("User {0} already has an assignment for {1}.").format(
					self.user, self.css_organizational_unit
				)
			)
