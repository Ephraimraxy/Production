from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch import (
	make_material_request,
)


class TestSparePartMaterialRequest(TestCase):
	def make_watch(self, unit):
		return SimpleNamespace(
			css_organizational_unit=unit,
			shortage_qty=2,
			item_code="PART-1",
			warehouse="WH-1",
			save=Mock(),
		)

	def test_request_uses_company_and_unit_from_the_selected_watch_scope(self):
		watch = self.make_watch("UNIT-B")
		request = SimpleNamespace(append=Mock(), insert=Mock(), name="MAT-REQ-1")

		with (
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.only_for"
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.get_doc",
				return_value=watch,
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.db.get_value",
				return_value="COMPANY-B",
			) as get_value,
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.new_doc",
				return_value=request,
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.utils.nowdate",
				return_value="2026-12-23",
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.utils.add_days",
				return_value="2026-12-30",
			),
		):
			result = make_material_request(["WATCH-1"])

		self.assertEqual(result, "MAT-REQ-1")
		get_value.assert_called_once_with(
			"CSS Organizational Unit", "UNIT-B", "company"
		)
		self.assertEqual(request.company, "COMPANY-B")
		self.assertEqual(request.css_organizational_unit, "UNIT-B")
		request.append.assert_called_once_with(
			"items",
			{
				"item_code": "PART-1",
				"qty": 2,
				"schedule_date": "2026-12-30",
				"warehouse": "WH-1",
			},
		)
		request.insert.assert_called_once_with()

	def test_rejects_short_watches_from_multiple_units(self):
		watches = [self.make_watch("UNIT-A"), self.make_watch("UNIT-B")]

		with (
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.only_for"
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.get_doc",
				side_effect=watches,
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.new_doc"
			) as new_doc,
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.throw",
				side_effect=ValueError,
			) as throw,
		):
			with self.assertRaises(ValueError):
				make_material_request(["WATCH-A", "WATCH-B"])

		throw.assert_called_once()
		new_doc.assert_not_called()
