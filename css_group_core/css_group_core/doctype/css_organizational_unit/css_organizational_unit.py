import frappe
from frappe import _
from frappe.model.document import Document

PARENT_TYPES = {
	"Company": {"Group"},
	"Factory": {"Company"},
	"Department": {"Company", "Factory", "Department"},
	"Production Unit": {"Factory", "Department"},
	"Production Line": {"Production Unit"},
}
UNIT_TYPES = {"Group", *PARENT_TYPES}


class CSSOrganizationalUnit(Document):
	def validate(self):
		self.validate_unit_type()
		self.validate_parent()
		self.validate_company()
		self.validate_unique_company_node()
		self.validate_parent_chain()
		self.validate_existing_children()
		self.validate_unit_code()

	def validate_unit_type(self):
		if self.unit_type not in UNIT_TYPES:
			frappe.throw(_("Select a valid organizational unit type."))

	def validate_parent(self):
		if self.unit_type == "Group":
			if self.parent_unit:
				frappe.throw(_("A Group unit cannot have a parent."))
			default_company = frappe.defaults.get_user_default("Company")
			if self.company and self.company != default_company:
				frappe.throw(_("A Group unit cannot be linked to a legal Company."))
			self.company = None
			return

		if not self.parent_unit:
			frappe.throw(_("A parent organizational unit is required for {0}.").format(self.unit_type))

		parent_type = frappe.db.get_value("CSS Organizational Unit", self.parent_unit, "unit_type")
		if parent_type not in PARENT_TYPES[self.unit_type]:
			allowed = ", ".join(sorted(PARENT_TYPES[self.unit_type]))
			frappe.throw(
				_("A {0} unit must be parented to one of: {1}.").format(self.unit_type, allowed)
			)

	def validate_company(self):
		if self.unit_type == "Group":
			return

		if not self.company:
			frappe.throw(_("A legal Company is required for every non-Group unit."))

		if self.unit_type == "Company":
			return

		parent_company = frappe.db.get_value("CSS Organizational Unit", self.parent_unit, "company")
		if self.company != parent_company:
			frappe.throw(_("The legal Company must match the parent organizational unit."))

	def validate_unique_company_node(self):
		if self.unit_type != "Company":
			return

		existing = frappe.db.get_value(
			"CSS Organizational Unit",
			{"unit_type": "Company", "company": self.company},
			"name",
		)
		if existing and existing != self.name:
			frappe.throw(_("A Company node already exists for {0}.").format(self.company))

	def validate_parent_chain(self):
		current = self.parent_unit
		visited = set()

		while current:
			if current == self.name or current in visited:
				frappe.throw(_("Organizational units cannot contain a parent cycle."))

			visited.add(current)
			current = frappe.db.get_value("CSS Organizational Unit", current, "parent_unit")

	def validate_existing_children(self):
		if self.is_new():
			return

		children = frappe.get_all(
			"CSS Organizational Unit",
			filters={"parent_unit": self.name},
			fields=["name", "unit_type", "company"],
			ignore_permissions=True,
		)
		allowed_children = {parent_type for parent_type, parents in PARENT_TYPES.items() if self.unit_type in parents}

		for child in children:
			if child.unit_type not in allowed_children:
				frappe.throw(
					_("Cannot change this unit because child {0} would have an invalid parent type.").format(
						child.name
					)
				)

			if child.unit_type != "Company" and child.company != self.company:
				frappe.throw(
					_("Cannot change the legal Company because child {0} belongs to another Company.").format(
						child.name
					)
				)

	def validate_unit_code(self):
		if not self.is_new() and self.has_value_changed("unit_code"):
			frappe.throw(_("Unit Code cannot be changed after creation."))
