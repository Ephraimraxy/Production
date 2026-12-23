from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe
from css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch import (
	CSSSparePartWatch,
	make_material_request,
)
from css_group_core.warehouse_access import (
	get_warehouse_names_for_unit,
	validate_warehouse_sharing,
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

	def test_stock_query_is_limited_to_unit_and_explicitly_shared_warehouses(self):
		watch = SimpleNamespace(
			css_organizational_unit="UNIT-A",
			warehouse=None,
			item_code="PART-1",
			next_service_date=None,
			minimum_qty=5,
			upcoming_need_qty=0,
			lead_time_days=0,
		)

		with (
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.get_warehouse_names_for_unit",
				return_value=["WH-UNIT-A", "WH-SHARED"],
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.get_all",
				return_value=[frappe._dict(actual_qty=6)],
			) as get_all,
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.watch_status",
				return_value={"shortage_qty": 0, "status": "OK"},
			),
		):
			CSSSparePartWatch.validate(watch)

		get_all.assert_called_once_with(
			"Bin",
			filters={
				"item_code": "PART-1",
				"warehouse": ["in", ["WH-UNIT-A", "WH-SHARED"]],
			},
			fields=["actual_qty"],
			ignore_permissions=True,
		)
		self.assertEqual(watch.stock_qty, 6)

	def test_rejects_warehouse_not_assigned_or_shared_with_watch_unit(self):
		watch = SimpleNamespace(
			css_organizational_unit="UNIT-A",
			warehouse="WH-UNIT-B",
			item_code="PART-1",
		)

		with (
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.get_warehouse_names_for_unit",
				return_value=["WH-UNIT-A"],
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch._",
				side_effect=lambda message: message,
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.throw",
				side_effect=ValueError,
			) as throw,
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.get_all"
			) as get_all,
		):
			with self.assertRaises(ValueError):
				CSSSparePartWatch.validate(watch)

		throw.assert_called_once()
		get_all.assert_not_called()

	def test_requires_a_configured_warehouse_scope_before_calculating_stock(self):
		watch = SimpleNamespace(css_organizational_unit="UNIT-A")

		with (
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.get_warehouse_names_for_unit",
				return_value=[],
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch._",
				side_effect=lambda message: message,
			),
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.throw",
				side_effect=ValueError,
			) as throw,
			patch(
				"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.frappe.get_all"
			) as get_all,
		):
			with self.assertRaises(ValueError):
				CSSSparePartWatch.validate(watch)

		throw.assert_called_once()
		get_all.assert_not_called()

	def test_get_warehouse_names_includes_only_same_company_shared_warehouses(self):
		unit = frappe._dict(company="COMPANY-A", is_active=1)
		with (
			patch(
				"css_group_core.warehouse_access.frappe.db.get_value",
				return_value=unit,
			),
			patch(
				"css_group_core.warehouse_access.frappe.get_all",
				side_effect=[
					["WH-UNIT-A"],
					["WH-SHARED-A", "WH-OTHER-COMPANY"],
					["WH-SHARED-A"],
				],
			) as get_all,
		):
			names = get_warehouse_names_for_unit("UNIT-A")

		self.assertEqual(names, ["WH-SHARED-A", "WH-UNIT-A"])
		self.assertEqual(get_all.call_count, 3)
		self.assertEqual(
			get_all.call_args_list[1].kwargs["filters"],
			{
				"css_organizational_unit": "UNIT-A",
				"parenttype": "Warehouse",
				"parentfield": "css_shared_with_units",
			},
		)
		self.assertEqual(
			get_all.call_args_list[2].kwargs["filters"],
			{
				"name": ["in", ["WH-SHARED-A", "WH-OTHER-COMPANY"]],
				"company": "COMPANY-A",
				"disabled": 0,
			},
		)

	def test_rejects_shared_unit_from_another_company(self):
		doc = frappe._dict(
			company="COMPANY-A",
			css_organizational_unit="UNIT-A",
			css_shared_with_units=[
				frappe._dict(css_organizational_unit="UNIT-B")
			],
		)
		units = [
			frappe._dict(
				name="UNIT-A",
				company="COMPANY-A",
				unit_type="Factory",
				is_active=1,
			),
			frappe._dict(
				name="UNIT-B",
				company="COMPANY-B",
				unit_type="Factory",
				is_active=1,
			),
		]

		with (
			patch(
				"css_group_core.warehouse_access.frappe.get_all",
				return_value=units,
			),
			patch(
				"css_group_core.warehouse_access._",
				side_effect=lambda message: message,
			),
			patch(
				"css_group_core.warehouse_access.frappe.throw",
				side_effect=ValueError,
			) as throw,
		):
			with self.assertRaises(ValueError):
				validate_warehouse_sharing(doc)

		throw.assert_called_once()

	def test_accepts_explicit_shared_unit_in_the_same_company(self):
		doc = frappe._dict(
			company="COMPANY-A",
			css_organizational_unit="UNIT-A",
			css_shared_with_units=[
				frappe._dict(css_organizational_unit="UNIT-B")
			],
		)
		units = [
			frappe._dict(
				name="UNIT-A",
				company="COMPANY-A",
				unit_type="Factory",
				is_active=1,
			),
			frappe._dict(
				name="UNIT-B",
				company="COMPANY-A",
				unit_type="Factory",
				is_active=1,
			),
		]

		with (
			patch(
				"css_group_core.warehouse_access.frappe.get_all",
				return_value=units,
			),
			patch("css_group_core.warehouse_access.is_system_manager", return_value=True),
		):
			validate_warehouse_sharing(doc)

	def test_non_admin_must_have_access_to_each_shared_unit(self):
		doc = frappe._dict(
			company="COMPANY-A",
			css_organizational_unit="UNIT-A",
			css_shared_with_units=[
				frappe._dict(css_organizational_unit="UNIT-B")
			],
		)
		units = [
			frappe._dict(
				name="UNIT-A",
				company="COMPANY-A",
				unit_type="Factory",
				is_active=1,
			),
			frappe._dict(
				name="UNIT-B",
				company="COMPANY-A",
				unit_type="Factory",
				is_active=1,
			),
		]

		with (
			patch(
				"css_group_core.warehouse_access.frappe.get_all",
				return_value=units,
			),
			patch("css_group_core.warehouse_access.is_system_manager", return_value=False),
			patch(
				"css_group_core.warehouse_access.get_accessible_unit_names",
				return_value={"UNIT-A"},
			),
			patch(
				"css_group_core.warehouse_access._",
				side_effect=lambda message: message,
			),
			patch(
				"css_group_core.warehouse_access.frappe.throw",
				side_effect=ValueError,
			) as throw,
		):
			with self.assertRaises(ValueError):
				validate_warehouse_sharing(doc)

		throw.assert_called_once()
