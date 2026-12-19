import uuid
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core.permissions import (
	SCOPED_DOCTYPES,
	batch_query,
	inherit_operational_unit,
	permission_applies_to_organization_unit,
	resolve_accessible_unit_names,
	scoped_document_has_permission,
	validate_operational_document,
	work_order_query,
)

IGNORE_TEST_RECORD_DEPENDENCIES = ["Company"]


class TestCSSOrganizationalUnit(FrappeTestCase):
	def setUp(self):
		self.suffix = uuid.uuid4().hex[:8].upper()
		self.created_unit_names = []
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		self.assertTrue(self.company, "The CSS Group Company must exist on the test site.")

	def tearDown(self):
		for name in reversed(self.created_unit_names):
			if frappe.db.exists("CSS Organizational Unit", name):
				frappe.delete_doc(
					"CSS Organizational Unit",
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
			self.assertTrue(frappe.get_meta(doctype).has_field("css_organizational_unit"), doctype)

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
			self.assertIsNone(scoped_document_has_permission(doc, "operator@example.invalid", "read"))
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
