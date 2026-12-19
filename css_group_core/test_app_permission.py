from unittest import TestCase
from unittest.mock import patch

from css_group_core.permissions import has_app_permission


class TestCSSOperationsAppPermission(TestCase):
	def test_css_core_roles_and_system_manager_can_access_app(self):
		for role in ("CSS Core User", "CSS Core Manager", "System Manager"):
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
