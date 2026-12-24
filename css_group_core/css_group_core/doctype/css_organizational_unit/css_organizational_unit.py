import frappe
from frappe import _
from frappe.model.document import Document


class CSSOrganizationalUnit(Document):
	def validate(self):
		self.validate_unit_type()
		self.validate_parent()
		self.validate_company()
		self.validate_unique_company_node()
		self.validate_parent_chain()
		self.validate_existing_children()
		self.validate_unit_code()
		self.validate_change_reason()

	def validate_unit_type(self):
		self._unit_type_config = frappe.db.get_value(
			"CSS Organizational Unit Type",
			self.unit_type,
			["is_root_type", "is_company_type", "is_active"],
			as_dict=True,
		)
		if not self._unit_type_config or not self._unit_type_config.is_active:
			frappe.throw(_("Select a valid organizational unit type."))

	def validate_parent(self):
		if self._unit_type_config.is_root_type:
			if self.parent_unit:
				frappe.throw(_("A root organizational unit cannot have a parent."))
			if self.company:
				frappe.throw(_("A root organizational unit cannot be linked to a legal Company."))
			return

		if not self.parent_unit:
			frappe.throw(_("A parent organizational unit is required for {0}.").format(self.unit_type))

		parent = frappe.db.get_value(
			"CSS Organizational Unit",
			self.parent_unit,
			["unit_type", "is_active"],
			as_dict=True,
		)
		if not parent or not parent.is_active:
			frappe.throw(_("Select an active parent organizational unit."))
		parent_type = parent.unit_type
		allowed = set(
			frappe.get_all(
				"CSS Organizational Unit Allowed Parent",
				filters={
					"parent": self.unit_type,
					"parenttype": "CSS Organizational Unit Type",
					"parentfield": "allowed_parent_types",
				},
				pluck="parent_unit_type",
				ignore_permissions=True,
			)
		)
		if parent_type not in allowed:
			allowed_labels = ", ".join(sorted(allowed)) or _("none configured")
			frappe.throw(
				_("A {0} unit must be parented to one of its configured parent types: {1}.").format(
					self.unit_type, allowed_labels
				)
			)

	def validate_company(self):
		if self._unit_type_config.is_root_type:
			return

		if not self.company:
			frappe.throw(_("A legal Company is required for every non-Group unit."))

		if self._unit_type_config.is_company_type:
			return

		parent_company = frappe.db.get_value("CSS Organizational Unit", self.parent_unit, "company")
		if self.company != parent_company:
			frappe.throw(_("The legal Company must match the parent organizational unit."))

	def validate_unique_company_node(self):
		if not self._unit_type_config.is_company_type:
			return

		existing = frappe.db.get_value(
			"CSS Organizational Unit",
			{"unit_type": self.unit_type, "company": self.company},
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
		allowed_children = set(
			frappe.get_all(
				"CSS Organizational Unit Allowed Parent",
				filters={
					"parent_unit_type": self.unit_type,
					"parenttype": "CSS Organizational Unit Type",
					"parentfield": "allowed_parent_types",
				},
				pluck="parent",
				ignore_permissions=True,
			)
		)

		for child in children:
			if child.unit_type not in allowed_children:
				frappe.throw(
					_("Cannot change this unit because child {0} would have an invalid parent type.").format(
						child.name
					)
				)

			if not self._unit_type_config.is_root_type and child.company != self.company:
				frappe.throw(
					_("Cannot change the legal Company because child {0} belongs to another Company.").format(
						child.name
					)
				)

	def validate_unit_code(self):
		if not self.is_new() and self.has_value_changed("unit_code"):
			frappe.throw(_("Unit Code cannot be changed after creation."))

	def validate_change_reason(self):
		from css_group_core.organizational_unit_admin import validate_change_reason

		validate_change_reason(self)

		before = self.get_doc_before_save()
		if not before or not before.is_active or self.is_active:
			return

		units = frappe.get_all(
			"CSS Organizational Unit",
			fields=["name", "parent_unit", "is_active"],
			ignore_permissions=True,
		)
		children_by_parent = {}
		for unit in units:
			if unit.parent_unit:
				children_by_parent.setdefault(unit.parent_unit, []).append(unit)

		pending = [self.name]
		while pending:
			parent_name = pending.pop()
			for child in children_by_parent.get(parent_name, []):
				if child.is_active:
					frappe.throw(
						_("Deactivate active descendant {0} before deactivating this unit.").format(
							child.name
						)
					)
				pending.append(child.name)
