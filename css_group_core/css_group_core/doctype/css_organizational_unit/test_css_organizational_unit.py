import uuid
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core.permissions import (
	SCOPED_DOCTYPES,
	batch_query,
	get_accessible_unit_names,
	inherit_operational_unit,
	permission_applies_to_organization_unit,
	resolve_accessible_unit_names,
	scoped_document_has_permission,
	validate_operational_document,
	work_order_query,
)
from css_group_core.warehouse_access import get_warehouse_names_for_unit

IGNORE_TEST_RECORD_DEPENDENCIES = ["Company"]


class TestCSSOrganizationalUnit(FrappeTestCase):
	def setUp(self):
		self.suffix = uuid.uuid4().hex[:8].upper()
		self.created_unit_names = []
		self.created_unit_type_names = []
		self.created_user_names = []
		self.created_permission_names = []
		self.created_access_names = []
		self.created_energy_reading_names = []
		self.created_warehouse_names = []
		frappe.set_user("Administrator")
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		self.assertTrue(self.company, "The CSS Group Company must exist on the test site.")

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in reversed(self.created_permission_names):
			if frappe.db.exists("User Permission", name):
				frappe.delete_doc("User Permission", name, force=True, ignore_permissions=True)
		for name in reversed(self.created_access_names):
			if frappe.db.exists("CSS Organizational Unit Access", name):
				frappe.delete_doc(
					"CSS Organizational Unit Access",
					name,
					force=True,
					ignore_permissions=True,
				)
		for name in reversed(self.created_energy_reading_names):
			if frappe.db.exists("CSS Energy Reading", name):
				frappe.delete_doc("CSS Energy Reading", name, force=True, ignore_permissions=True)
		for name in reversed(self.created_warehouse_names):
			if frappe.db.exists("Warehouse", name):
				frappe.delete_doc("Warehouse", name, force=True, ignore_permissions=True)
		for name in reversed(self.created_unit_names):
			if frappe.db.exists("CSS Organizational Unit", name):
				frappe.delete_doc(
					"CSS Organizational Unit",
					name,
					force=True,
					ignore_permissions=True,
				)
		for name in reversed(self.created_user_names):
			if frappe.db.exists("User", name):
				frappe.delete_doc("User", name, force=True, ignore_permissions=True)
		for name in reversed(self.created_unit_type_names):
			if frappe.db.exists("CSS Organizational Unit Type", name):
				frappe.delete_doc(
					"CSS Organizational Unit Type",
					name,
					force=True,
					ignore_permissions=True,
				)
		super().tearDown()

	def create_unit(self, unit_type, suffix, parent_unit=None, company=None):
		unit = frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit",
				"unit_code": f"CSSCORE-TEST-{self.suffix}-{suffix}",
				"unit_name": f"TEST {suffix}",
				"unit_type": unit_type,
				"parent_unit": parent_unit,
				"company": company,
			}
		).insert(ignore_permissions=True)
		self.created_unit_names.append(unit.name)
		return unit

	def create_unit_type(self, name, parent_types):
		unit_type = frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit Type",
				"unit_type_name": name,
				"allowed_parent_types": [
					{"parent_unit_type": parent_type} for parent_type in parent_types
				],
			}
		).insert(ignore_permissions=True)
		self.created_unit_type_names.append(unit_type.name)
		return unit_type

	def create_company(self):
		company_suffix = self.suffix[:4]
		company = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": f"Scope Test {self.suffix}",
				"abbr": f"T{company_suffix}",
				"default_currency": frappe.db.get_value("Company", self.company, "default_currency"),
				"country": frappe.db.get_value("Company", self.company, "country"),
			}
		).insert(ignore_permissions=True)
		return company.name

	def create_user(self, role="CSS Core User"):
		email = f"scope-test-{self.suffix}-{len(self.created_user_names)}@example.com"
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Scope Test",
				"user_type": "System User",
				"roles": [{"role": role}],
			}
		).insert(ignore_permissions=True)
		self.created_user_names.append(user.name)
		return user.name

	def create_scoped_user(
		self, permission_doctype, permission_value, role="CSS Core User"
	):
		user_name = self.create_user(role)
		if permission_doctype == "CSS Organizational Unit":
			access = frappe.get_doc(
				{
					"doctype": "CSS Organizational Unit Access",
					"user": user_name,
					"css_organizational_unit": permission_value,
				}
			).insert(ignore_permissions=True)
			self.created_access_names.append(access.name)
			return user_name

		permission = frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user_name,
				"allow": permission_doctype,
				"for_value": permission_value,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
		self.created_permission_names.append(permission.name)
		return user_name

	def create_energy_reading(self, company, unit):
		doc = frappe.get_doc(
			{
				"doctype": "CSS Energy Reading",
				"company": company,
				"css_organizational_unit": unit,
				"reading_date": "2026-12-01",
				"grid_kwh": 10,
			}
		).insert(ignore_permissions=True)
		self.created_energy_reading_names.append(doc.name)
		return doc.name

	def create_warehouse(self, company, unit, shared_units=None):
		doc = frappe.get_doc(
			{
				"doctype": "Warehouse",
				"warehouse_name": f"Scope Test Warehouse {self.suffix}",
				"company": company,
				"css_organizational_unit": unit,
				"css_shared_with_units": [
					{"css_organizational_unit": shared_unit}
					for shared_unit in shared_units or []
				],
			}
		).insert(ignore_permissions=True)
		self.created_warehouse_names.append(doc.name)
		return doc

	def test_valid_group_to_production_line_hierarchy(self):
		group = self.create_unit("Group", "GROUP")
		company = self.create_unit("Company", "COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "FACTORY", company.name, self.company)
		department = self.create_unit("Department", "DEPARTMENT", factory.name, self.company)
		unit = self.create_unit("Production Unit", "UNIT", department.name, self.company)
		line = self.create_unit("Production Line", "LINE", unit.name, self.company)

		self.assertFalse(group.company)
		self.assertEqual(line.parent_unit, unit.name)
		self.assertEqual(line.company, self.company)

	def test_custom_unit_type_can_add_an_administrable_hierarchy_level(self):
		group = self.create_unit("Group", "DYNAMIC-GROUP")
		company = self.create_unit("Company", "DYNAMIC-COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "DYNAMIC-FACTORY", company.name, self.company)
		custom_type = self.create_unit_type("Regional Office", ["Factory"])
		region = self.create_unit(
			custom_type.name,
			"REGION",
			factory.name,
			self.company,
		)

		self.assertEqual(region.unit_type, custom_type.name)
		self.assertEqual(region.parent_unit, factory.name)

	def test_default_unit_types_are_admin_managed_records(self):
		for unit_type in (
			"Group",
			"Company",
			"Factory",
			"Department",
			"Production Unit",
			"Production Line",
		):
			self.assertTrue(
				frappe.db.exists("CSS Organizational Unit Type", unit_type),
				unit_type,
			)

		department_parents = frappe.get_all(
			"CSS Organizational Unit Allowed Parent",
			filters={
				"parent": "Department",
				"parenttype": "CSS Organizational Unit Type",
				"parentfield": "allowed_parent_types",
			},
			pluck="parent_unit_type",
		)
		self.assertIn("Department", department_parents)

	def test_unit_type_label_change_requires_reason_and_keeps_stable_identifier(self):
		unit_type = self.create_unit_type("Regional Office", ["Factory"])
		stable_type_id = unit_type.name
		unit_type.unit_type_name = "Regional Division"

		with self.assertRaises(frappe.ValidationError):
			unit_type.save(ignore_permissions=True)

		unit_type.reload()
		unit_type.unit_type_name = "Regional Division"
		unit_type.change_reason = "Approved terminology update"
		unit_type.save(ignore_permissions=True)
		self.assertEqual(unit_type.name, stable_type_id)
		unit_type.unit_type_name = "Regional Area"
		with self.assertRaises(frappe.ValidationError):
			unit_type.save(ignore_permissions=True)
		unit_type.reload()
		unit_type.unit_type_name = "Regional Area"
		unit_type.change_reason = "Second approved terminology update"
		unit_type.save(ignore_permissions=True)

	def test_structural_edit_requires_reason_and_records_version(self):
		group = self.create_unit("Group", "CHANGE-GROUP")
		company = self.create_unit("Company", "CHANGE-COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "CHANGE-FACTORY", company.name, self.company)
		original_code = factory.unit_code
		factory.unit_name = "Renamed Factory"

		with self.assertRaises(frappe.ValidationError):
			factory.save(ignore_permissions=True)

		factory.reload()
		factory.unit_name = "Renamed Factory"
		factory.change_reason = "Approved name correction"
		factory.save(ignore_permissions=True, ignore_version=False)
		self.assertEqual(factory.unit_code, original_code)
		self.assertTrue(
			frappe.db.exists(
				"Version",
				{"ref_doctype": "CSS Organizational Unit", "docname": factory.name},
			)
		)
		factory.unit_name = "Renamed Factory Again"
		with self.assertRaises(frappe.ValidationError):
			factory.save(ignore_permissions=True)
		factory.reload()
		factory.unit_name = "Renamed Factory Again"
		factory.change_reason = "Second approved name correction"
		factory.save(ignore_permissions=True, ignore_version=False)

	def test_active_unit_cannot_be_deactivated_with_active_descendants(self):
		group = self.create_unit("Group", "INACTIVE-GROUP")
		company = self.create_unit("Company", "INACTIVE-COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "INACTIVE-FACTORY", company.name, self.company)
		self.create_unit("Department", "INACTIVE-DEPARTMENT", factory.name, self.company)
		factory.is_active = 0
		factory.change_reason = "Factory closure review"

		with self.assertRaises(frappe.ValidationError):
			factory.save(ignore_permissions=True)

	def test_change_impact_preview_counts_scoped_descendant_records(self):
		from css_group_core.organizational_unit_admin import get_change_impact

		group = self.create_unit("Group", "IMPACT-GROUP")
		company = self.create_unit("Company", "IMPACT-COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "IMPACT-FACTORY", company.name, self.company)
		department = self.create_unit("Department", "IMPACT-DEPARTMENT", factory.name, self.company)
		self.create_energy_reading(self.company, department.name)

		impact = get_change_impact(factory.name, proposed_parent=company.name)
		self.assertEqual(impact["subtree_unit_count"], 2)
		self.assertEqual(impact["scoped_record_counts"]["CSS Energy Reading"], 1)
		self.assertTrue(impact["historical_records_unchanged"])

	def test_change_impact_preview_requires_configuration_admin_role(self):
		from css_group_core.organizational_unit_admin import get_change_impact

		with (
			patch("css_group_core.organizational_unit_admin.frappe.get_roles", return_value=[]),
			self.assertRaises(frappe.PermissionError),
		):
			get_change_impact("UNIT-DOES-NOT-EXIST")

	def test_admin_workspace_is_restricted_and_has_configuration_entry_points(self):
		workspace = frappe.get_doc("Workspace", "CSS Administration")
		roles = {row.role for row in workspace.roles}
		link_targets = {row.link_to for row in workspace.links if row.link_type == "DocType"}

		self.assertFalse(workspace.public)
		self.assertEqual(roles, {"CSS Core Manager", "System Manager"})
		self.assertIn("CSS Organizational Unit Type", link_targets)
		self.assertIn("Workflow", link_targets)
		self.assertIn("BOM", link_targets)

	def test_configuration_manager_can_bootstrap_org_tree_without_unit_grant(self):
		user = self.create_user("CSS Core Manager")
		frappe.set_user(user)
		self.assertFalse(get_accessible_unit_names(user))
		self.assertTrue(frappe.has_permission("CSS Organizational Unit", ptype="create"))

		group = frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit",
				"unit_code": f"CSSCORE-TEST-{self.suffix}-ADMIN-GROUP",
				"unit_name": "Administrator-created Group",
				"unit_type": "Group",
			}
		).insert()
		self.created_unit_names.append(group.name)
		self.assertEqual(group.unit_type, "Group")
		frappe.set_user("Administrator")

	def test_group_cannot_be_linked_to_a_legal_company(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_unit("Group", "BAD-GROUP", company="OTHER-COMPANY")

	def test_parent_type_is_enforced(self):
		group = self.create_unit("Group", "GROUP")
		company = self.create_unit("Company", "COMPANY", group.name, self.company)
		department = self.create_unit("Department", "DEPARTMENT", company.name, self.company)

		with self.assertRaises(frappe.ValidationError):
			self.create_unit("Factory", "BAD-FACTORY", department.name, self.company)

	def test_child_company_must_match_parent(self):
		group = self.create_unit("Group", "GROUP")
		company = self.create_unit("Company", "COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "FACTORY", company.name, self.company)

		with self.assertRaises(frappe.ValidationError):
			self.create_unit("Department", "BAD-DEPARTMENT", factory.name, "OTHER-COMPANY")

	def test_company_node_is_unique(self):
		group_a = self.create_unit("Group", "GROUP-A")
		group_b = self.create_unit("Group", "GROUP-B")
		self.create_unit("Company", "COMPANY-A", group_a.name, self.company)

		with self.assertRaises(frappe.ValidationError):
			self.create_unit("Company", "COMPANY-B", group_b.name, self.company)

	def test_scope_expands_to_descendants(self):
		units = [
			{"name": "GROUP", "parent_unit": None, "company": None},
			{"name": "COMPANY", "parent_unit": "GROUP", "company": "CSS Group"},
			{"name": "FACTORY", "parent_unit": "COMPANY", "company": "CSS Group"},
			{"name": "DEPARTMENT", "parent_unit": "FACTORY", "company": "CSS Group"},
			{"name": "OTHER-FACTORY", "parent_unit": "COMPANY", "company": "Other Company"},
		]

		self.assertEqual(
			resolve_accessible_unit_names(
				units,
				[{"for_value": "FACTORY", "hide_descendants": 0}],
				set(),
			),
			{"FACTORY", "DEPARTMENT"},
		)
		self.assertEqual(
			resolve_accessible_unit_names(units, [], {"CSS Group"}),
			{"COMPANY", "FACTORY", "DEPARTMENT"},
		)

	def test_scope_honors_hidden_descendants(self):
		units = [
			{"name": "FACTORY", "parent_unit": None, "company": "CSS Group"},
			{"name": "DEPARTMENT", "parent_unit": "FACTORY", "company": "CSS Group"},
		]

		self.assertEqual(
			resolve_accessible_unit_names(
				units,
				[{"for_value": "FACTORY", "hide_descendants": 1}],
				set(),
			),
			{"FACTORY"},
		)

	def test_scope_honors_user_permission_applicability(self):
		self.assertTrue(permission_applies_to_organization_unit({"applicable_for": None}))
		self.assertTrue(
			permission_applies_to_organization_unit({"applicable_for": "CSS Organizational Unit"})
		)
		self.assertFalse(permission_applies_to_organization_unit({"applicable_for": "Work Order"}))

	def test_scope_without_assignments_is_empty(self):
		self.assertEqual(resolve_accessible_unit_names([], [], set()), set())

	def test_scoped_doctypes_have_unit_fields(self):
		for doctype in SCOPED_DOCTYPES:
			field = frappe.get_meta(doctype).get_field("css_organizational_unit")
			self.assertTrue(field, doctype)
			self.assertEqual(field.options, "CSS Organizational Unit", doctype)
			self.assertFalse(field.ignore_user_permissions, f"{doctype}.{field.fieldname}")
		unit_type_field = frappe.get_meta("CSS Organizational Unit").get_field("unit_type")
		self.assertEqual(unit_type_field.fieldtype, "Link")
		self.assertEqual(unit_type_field.options, "CSS Organizational Unit Type")
		shared_warehouses = frappe.get_meta("Warehouse").get_field("css_shared_with_units")
		self.assertTrue(shared_warehouses)
		self.assertEqual(shared_warehouses.fieldtype, "Table")
		self.assertEqual(shared_warehouses.options, "CSS Warehouse Shared Unit")
		self.assertTrue(frappe.get_meta("CSS Warehouse Shared Unit").istable)

	def test_warehouse_is_visible_to_a_unit_only_when_explicitly_shared(self):
		group = self.create_unit("Group", "SHARED-WH-GROUP")
		company_unit = self.create_unit(
			"Company", "SHARED-WH-COMPANY", group.name, self.company
		)
		source_unit = self.create_unit(
			"Factory", "SHARED-WH-SOURCE", company_unit.name, self.company
		)
		target_unit = self.create_unit(
			"Factory", "SHARED-WH-TARGET", company_unit.name, self.company
		)
		warehouse = self.create_warehouse(
			self.company, source_unit.name, [target_unit.name]
		)

		self.assertEqual(
			get_warehouse_names_for_unit(source_unit.name), [warehouse.name]
		)
		self.assertEqual(
			get_warehouse_names_for_unit(target_unit.name), [warehouse.name]
		)

	def test_scoped_document_permission_allows_only_assigned_units(self):
		doc = frappe._dict(
			{
				"doctype": "Work Order",
				"name": "TEST-WO",
				"css_organizational_unit": "UNIT-A",
			}
		)
		with (
			patch("css_group_core.permissions.is_system_manager", return_value=False),
			patch("css_group_core.permissions.get_accessible_unit_names", return_value={"UNIT-A"}),
		):
			self.assertTrue(scoped_document_has_permission(doc, "operator@example.invalid", "read"))
			doc.css_organizational_unit = "UNIT-B"
			self.assertFalse(scoped_document_has_permission(doc, "operator@example.invalid", "read"))
			doc.css_organizational_unit = None
			self.assertFalse(scoped_document_has_permission(doc, "operator@example.invalid", "read"))

	def test_scoped_query_filters_to_assigned_units(self):
		with (
			patch("css_group_core.permissions.is_system_manager", return_value=False),
			patch("css_group_core.permissions.get_accessible_unit_names", return_value={"UNIT-A"}),
		):
			query = work_order_query("operator@example.invalid")

		self.assertIn("`tabWork Order`.`css_organizational_unit`", query)
		self.assertIn(frappe.db.escape("UNIT-A"), query)
		self.assertNotIn("UNIT-B", query)

	def test_batch_scope_inherits_from_its_scoped_source(self):
		doc = frappe._dict(
			{
				"doctype": "Batch",
				"reference_doctype": "Purchase Receipt",
				"reference_name": "PR-1",
				"css_organizational_unit": None,
				"meta": frappe._dict(
					{
						"fields": [
							frappe._dict(
								{
									"fieldtype": "Dynamic Link",
									"options": "reference_doctype",
									"fieldname": "reference_name",
								}
							)
						]
					}
				),
			}
		)
		doc.set = lambda field, value: setattr(doc, field, value)

		with patch(
			"css_group_core.permissions.frappe.db.get_value", return_value="UNIT-A"
		):
			inherit_operational_unit(doc)

		self.assertEqual(doc.css_organizational_unit, "UNIT-A")

	def test_batch_query_filters_to_accessible_units(self):
		with (
			patch("css_group_core.permissions.is_system_manager", return_value=False),
			patch("css_group_core.permissions.get_accessible_unit_names", return_value={"UNIT-A"}),
		):
			query = batch_query("operator@example.invalid")

		self.assertIn("`tabBatch`.`css_organizational_unit`", query)
		self.assertIn(frappe.db.escape("UNIT-A"), query)
		self.assertNotIn("UNIT-B", query)

	def test_operational_records_require_an_authorized_unit(self):
		group = self.create_unit("Group", "GROUP")
		company = self.create_unit("Company", "COMPANY", group.name, self.company)
		allowed_unit = self.create_unit("Factory", "ALLOWED", company.name, self.company)
		other_unit = self.create_unit("Factory", "OTHER", company.name, self.company)
		doc = frappe.get_doc(
			{
				"doctype": "Work Order",
				"company": self.company,
				"css_organizational_unit": allowed_unit.name,
			}
		)

		with (
			patch("css_group_core.permissions.is_system_manager", return_value=False),
			patch(
				"css_group_core.permissions.get_accessible_unit_names",
				return_value={allowed_unit.name},
			),
		):
			validate_operational_document(doc)
			saved_doc = frappe._dict(
				{
					"doctype": "Work Order",
					"company": self.company,
					"css_organizational_unit": allowed_unit.name,
					"get_doc_before_save": lambda: True,
					"has_value_changed": lambda fieldname: True,
				}
			)
			with self.assertRaises(frappe.ValidationError):
				validate_operational_document(saved_doc)

			doc.css_organizational_unit = other_unit.name
			with self.assertRaises(frappe.ValidationError):
				validate_operational_document(doc)
			doc.css_organizational_unit = None
			with self.assertRaises(frappe.ValidationError):
				validate_operational_document(doc)

	def test_unit_access_assignment_rejects_duplicate_user_and_unit(self):
		group = self.create_unit("Group", "DUPLICATE-GROUP")
		company = self.create_unit("Company", "DUPLICATE-COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "DUPLICATE-FACTORY", company.name, self.company)
		user = self.create_user("CSS Core Manager")
		access = frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit Access",
				"user": user,
				"css_organizational_unit": factory.name,
			}
		).insert(ignore_permissions=True)
		self.created_access_names.append(access.name)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "CSS Organizational Unit Access",
					"user": user,
					"css_organizational_unit": factory.name,
				}
			).insert(ignore_permissions=True)

	def test_legacy_unit_permissions_migrate_to_access_records(self):
		from css_group_core.install import migrate_organizational_unit_user_permissions

		group = self.create_unit("Group", "LEGACY-GROUP")
		company = self.create_unit("Company", "LEGACY-COMPANY", group.name, self.company)
		factory = self.create_unit("Factory", "LEGACY-FACTORY", company.name, self.company)
		user = self.create_user()
		permission = frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "CSS Organizational Unit",
				"for_value": factory.name,
				"hide_descendants": 0,
			}
		).insert(ignore_permissions=True)
		self.created_permission_names.append(permission.name)
		scoped_permission = frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": "CSS Organizational Unit",
				"for_value": factory.name,
				"applicable_for": "Work Order",
				"hide_descendants": 1,
			}
		).insert(ignore_permissions=True)
		self.created_permission_names.append(scoped_permission.name)

		self.assertEqual(migrate_organizational_unit_user_permissions(), 1)
		self.assertFalse(frappe.db.exists("User Permission", permission.name))
		self.assertTrue(frappe.db.exists("User Permission", scoped_permission.name))
		access = frappe.get_all(
			"CSS Organizational Unit Access",
			filters={"user": user, "css_organizational_unit": factory.name},
			fields=["name", "hide_descendants"],
		)
		self.assertEqual(len(access), 1)
		self.assertFalse(access[0].hide_descendants)
		self.created_access_names.extend(row.name for row in access)
		self.assertEqual(migrate_organizational_unit_user_permissions(), 0)
		self.assertEqual(get_accessible_unit_names(user), {factory.name})

	def test_real_user_permissions_isolate_units_and_companies(self):
		other_company = self.create_company()

		group_a = self.create_unit("Group", "GROUP-A")
		company_a = self.create_unit("Company", "COMPANY-A", group_a.name, self.company)
		factory_a = self.create_unit("Factory", "FACTORY-A", company_a.name, self.company)
		department_a = self.create_unit(
			"Department", "DEPARTMENT-A", factory_a.name, self.company
		)
		peer_factory_a = self.create_unit("Factory", "PEER-FACTORY-A", company_a.name, self.company)

		group_b = self.create_unit("Group", "GROUP-B")
		company_b = self.create_unit("Company", "COMPANY-B", group_b.name, other_company)
		factory_b = self.create_unit("Factory", "FACTORY-B", company_b.name, other_company)

		unit_user = self.create_scoped_user("CSS Organizational Unit", factory_a.name)
		company_user = self.create_scoped_user("Company", self.company)
		company_manager = self.create_scoped_user(
			"Company", self.company, role="CSS Core Manager"
		)
		unscoped_user = self.create_user()

		frappe.set_user("Administrator")
		factory_reading = self.create_energy_reading(self.company, factory_a.name)
		department_reading = self.create_energy_reading(self.company, department_a.name)
		peer_reading = self.create_energy_reading(self.company, peer_factory_a.name)
		other_company_reading = self.create_energy_reading(other_company, factory_b.name)

		unit_access = {factory_a.name, department_a.name}
		company_access = {
			company_a.name,
			factory_a.name,
			department_a.name,
			peer_factory_a.name,
		}
		self.assertEqual(get_accessible_unit_names(unit_user), unit_access)
		self.assertEqual(get_accessible_unit_names(company_user), company_access)
		self.assertEqual(get_accessible_unit_names(unscoped_user), set())

		frappe.set_user(company_manager)
		new_department = frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit",
				"unit_code": f"CSSCORE-TEST-{self.suffix}-NEW",
				"unit_name": "TEST NEW",
				"unit_type": "Department",
				"parent_unit": factory_a.name,
				"company": self.company,
			}
		)
		self.assertTrue(
			frappe.has_permission(
				"CSS Organizational Unit", "create", doc=new_department
			)
		)
		company_reading = self.create_energy_reading(self.company, peer_factory_a.name)
		with self.assertRaises(frappe.ValidationError):
			self.create_energy_reading(other_company, factory_b.name)

		frappe.set_user(unit_user)
		self.assertEqual(
			set(frappe.get_list("CSS Organizational Unit", pluck="name")),
			unit_access,
		)
		from frappe.desk.search import search_link

		picker_units = search_link(
			"CSS Organizational Unit",
			txt="",
			page_length=20,
			reference_doctype="CSS Energy Reading",
			link_fieldname="css_organizational_unit",
		)
		self.assertEqual({row["value"] for row in picker_units}, unit_access)
		self.assertTrue(
			frappe.has_permission(
				"CSS Organizational Unit",
				"read",
				doc=frappe.get_doc("CSS Organizational Unit", factory_a.name),
			)
		)
		self.assertTrue(
			frappe.has_permission(
				"CSS Organizational Unit",
				"read",
				doc=frappe.get_doc("CSS Organizational Unit", department_a.name),
			)
		)
		self.assertFalse(
			frappe.has_permission(
				"CSS Organizational Unit",
				"read",
				doc=frappe.get_doc("CSS Organizational Unit", peer_factory_a.name),
			)
		)
		self.assertEqual(
			set(frappe.get_list("CSS Energy Reading", pluck="name")),
			{factory_reading, department_reading},
		)
		self.assertTrue(
			frappe.has_permission(
				"CSS Energy Reading",
				"read",
				doc=frappe.get_doc("CSS Energy Reading", factory_reading),
			)
		)
		self.assertFalse(
			frappe.has_permission(
				"CSS Energy Reading",
				"read",
				doc=frappe.get_doc("CSS Energy Reading", peer_reading),
			)
		)

		frappe.set_user(company_user)
		self.assertEqual(
			set(frappe.get_list("CSS Energy Reading", pluck="name")),
			{factory_reading, department_reading, peer_reading, company_reading},
		)
		self.assertFalse(
			frappe.has_permission(
				"CSS Energy Reading",
				"read",
				doc=frappe.get_doc("CSS Energy Reading", other_company_reading),
			)
		)

		frappe.set_user(company_manager)
		self.assertTrue(
			frappe.has_permission(
				"CSS Energy Reading",
				"write",
				doc=frappe.get_doc("CSS Energy Reading", factory_reading),
			)
		)
		self.assertTrue(
			frappe.has_permission(
				"CSS Energy Reading",
				"delete",
				doc=frappe.get_doc("CSS Energy Reading", factory_reading),
			)
		)
		self.assertFalse(
			frappe.has_permission(
				"CSS Energy Reading",
				"write",
				doc=frappe.get_doc("CSS Energy Reading", other_company_reading),
			)
		)
		self.assertFalse(
			frappe.has_permission(
				"CSS Energy Reading",
				"delete",
				doc=frappe.get_doc("CSS Energy Reading", other_company_reading),
			)
		)

		frappe.set_user(unscoped_user)
		self.assertEqual(frappe.get_list("CSS Energy Reading", pluck="name"), [])
		self.assertFalse(
			frappe.has_permission(
				"CSS Energy Reading",
				"read",
				doc=frappe.get_doc("CSS Energy Reading", factory_reading),
			)
		)
