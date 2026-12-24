import frappe
from frappe import _
from frappe.model.document import Document


class CSSOrganizationalUnitType(Document):
	def validate(self):
		self.validate_type_flags()
		self.validate_allowed_parents()
		self.validate_company_type_uniqueness()
		self.validate_existing_units()
		self.validate_change_reason()

	def validate_type_flags(self):
		if self.is_root_type and self.is_company_type:
			frappe.throw(_("A root unit type cannot also represent a legal Company."))
		if self.is_root_type and self.allowed_parent_types:
			frappe.throw(_("A root unit type cannot have allowed parent types."))
		if not self.is_root_type and not self.allowed_parent_types:
			frappe.throw(_("A non-root unit type must allow at least one parent type."))

	def validate_allowed_parents(self):
		parent_types = [row.parent_unit_type for row in self.allowed_parent_types]
		if len(parent_types) != len(set(parent_types)):
			frappe.throw(_("An allowed parent type can be selected only once."))
		if not self.is_active:
			references = frappe.get_all(
				"CSS Organizational Unit Allowed Parent",
				filters={
					"parent_unit_type": self.name,
					"parenttype": "CSS Organizational Unit Type",
					"parentfield": "allowed_parent_types",
				},
				limit=1,
				ignore_permissions=True,
			)
			if references:
				frappe.throw(_("A unit type used as an allowed parent cannot be deactivated."))

		for parent_type in parent_types:
			if parent_type == self.name:
				parent = frappe._dict(
					is_active=self.is_active,
					is_root_type=self.is_root_type,
				)
			else:
				parent = frappe.db.get_value(
					"CSS Organizational Unit Type",
					parent_type,
					["is_active", "is_root_type"],
					as_dict=True,
				)
			if not parent or not parent.is_active:
				frappe.throw(_("Allowed parent types must be active unit types."))
			if self.is_company_type and not parent.is_root_type:
				frappe.throw(_("A legal Company node type must be parented to a root unit type."))

	def validate_company_type_uniqueness(self):
		if not self.is_company_type or not self.is_active:
			return

		existing = frappe.db.get_value(
			"CSS Organizational Unit Type",
			{"is_company_type": 1, "is_active": 1},
			"name",
		)
		if existing and existing != self.name:
			frappe.throw(_("Only one unit type can represent a legal Company node."))

	def validate_existing_units(self):
		units = frappe.get_all(
			"CSS Organizational Unit",
			filters={"unit_type": self.name},
			fields=["name", "parent_unit", "company"],
			ignore_permissions=True,
		)
		if units and not self.is_active:
			frappe.throw(_("A unit type used by existing organizational units cannot be deactivated."))

		allowed_parent_types = {row.parent_unit_type for row in self.allowed_parent_types}
		for unit in units:
			if self.is_root_type and (unit.parent_unit or unit.company):
				frappe.throw(
					_("This type cannot become a root type while unit {0} has a parent or Company.").format(
						unit.name
					)
				)
			if not self.is_root_type and not unit.parent_unit:
				frappe.throw(
					_("This type cannot become a non-root type while unit {0} has no parent.").format(
						unit.name
					)
				)
			if unit.parent_unit:
				parent_type = frappe.db.get_value(
					"CSS Organizational Unit",
					unit.parent_unit,
					"unit_type",
				)
				if parent_type not in allowed_parent_types:
					frappe.throw(
						_("Update unit {0}'s parent before removing type {1} from its allowed parents.").format(
							unit.name, parent_type
						)
					)
			if self.is_company_type and not unit.company:
				frappe.throw(
					_("This type cannot represent a legal Company while unit {0} has no Company.").format(
						unit.name
					)
				)
			if (
				not self.is_root_type
				and not self.is_company_type
				and unit.company
				and frappe.db.get_value(
					"CSS Organizational Unit",
					unit.parent_unit,
					"company",
				)
				!= unit.company
			):
				frappe.throw(
					_("This type cannot use the current parent for unit {0}; its Company would not match.").format(
						unit.name
					)
				)

		child_units = frappe.get_all(
			"CSS Organizational Unit",
			filters={"parent_unit": ["in", [unit.name for unit in units]]},
			fields=["name", "unit_type"],
			ignore_permissions=True,
		) if units else []
		if child_units:
			allowed_child_types = set(frappe.get_all(
				"CSS Organizational Unit Allowed Parent",
				filters={
					"parent_unit_type": self.name,
					"parenttype": "CSS Organizational Unit Type",
					"parentfield": "allowed_parent_types",
				},
				pluck="parent",
				ignore_permissions=True,
			))
			changed_child_types = {
				child.unit_type
				for child in child_units
				if child.unit_type not in allowed_child_types
			}
			if changed_child_types:
				frappe.throw(
					_("Existing child unit types no longer allow this type as a parent: {0}.").format(
						", ".join(sorted(changed_child_types))
					)
				)

	def validate_change_reason(self):
		before = self.get_doc_before_save()
		if not before:
			return

		before_parents = sorted(row.parent_unit_type for row in before.allowed_parent_types)
		current_parents = sorted(row.parent_unit_type for row in self.allowed_parent_types)
		changed = (
			before.unit_type_name != self.unit_type_name
			or before.is_root_type != self.is_root_type
			or before.is_company_type != self.is_company_type
			or before.is_active != self.is_active
			or before_parents != current_parents
		)
		if changed and not (self.change_reason or "").strip():
			frappe.throw(_("Record a change reason before changing a unit type or its hierarchy rules."))
		if changed and self.change_reason == before.change_reason:
			frappe.throw(_("Enter a new change reason for each unit type configuration change."))
