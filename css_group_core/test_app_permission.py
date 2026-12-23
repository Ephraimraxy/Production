from unittest import TestCase
from unittest.mock import patch

from css_group_core.permissions import (
	has_app_permission,
	organization_unit_has_permission,
	scoped_document_has_permission,
)


class TestCSSOperationsAppPermission(TestCase):
	def test_css_core_roles_and_system_manager_can_access_app(self):
		for role in (
			"CSS Core User",
			"CSS Core Manager",
			"CSS Production Planner",
			"CSS Production Approver",
			"CSS Capacity Approver",
			"CSS Production Executor",
			"CSS Reconciliation Approver",
			"CSS Quality Inspector",
			"CSS Quality Approver",
			"CSS Food Safety Manager",
			"CSS Food Safety User",
			"CSS Maintenance Planner",
			"CSS Maintenance Technician",
			"CSS Safety Officer",
			"CSS Safety Approver",
			"System Manager",
		):
			with self.subTest(role=role), patch(
				"css_group_core.permissions.frappe.get_roles", return_value=[role]
			):
				self.assertTrue(has_app_permission())

	def test_unrelated_roles_cannot_access_app(self):
		with patch(
			"css_group_core.permissions.frappe.get_roles",
			return_value=["Manufacturing User", "Stock User"],
		):
			self.assertFalse(has_app_permission())

	def test_v16_hook_contract_returns_explicit_allow_and_deny(self):
		doc = type(
			"Doc",
			(),
			{"get": lambda self, key: "UNIT-A", "name": "UNIT-A", "parent_unit": "GROUP"},
		)()

		with (
			patch("css_group_core.permissions.is_system_manager", return_value=True),
		):
			self.assertTrue(scoped_document_has_permission(doc, "Administrator", "read"))
			self.assertTrue(organization_unit_has_permission(doc, "Administrator", "read"))

		with (
			patch("css_group_core.permissions.is_system_manager", return_value=False),
			patch(
				"css_group_core.permissions.get_accessible_unit_names",
				return_value={"UNIT-A"},
			),
		):
			self.assertTrue(scoped_document_has_permission(doc, "operator@example.invalid", "read"))
			self.assertTrue(
				organization_unit_has_permission(doc, "operator@example.invalid", "read")
			)

		doc.get = lambda key: "UNIT-B"
		with (
			patch("css_group_core.permissions.is_system_manager", return_value=False),
			patch(
				"css_group_core.permissions.get_accessible_unit_names",
				return_value={"UNIT-A"},
			),
		):
			self.assertFalse(scoped_document_has_permission(doc, "operator@example.invalid", "read"))
