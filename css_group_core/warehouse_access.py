import frappe
from frappe import _

from css_group_core.permissions import (
	ORGANIZATION_DOCTYPE,
	get_accessible_unit_names,
	is_system_manager,
)
from css_group_core.organizational_unit_types import is_root_unit_type


def get_warehouse_names_for_unit(unit_name):
	unit = frappe.db.get_value(
		ORGANIZATION_DOCTYPE,
		unit_name,
		["company", "is_active"],
		as_dict=True,
	)
	if not unit or not unit.company or not unit.is_active:
		return []
	company = unit.company

	warehouses = frappe.get_all(
		"Warehouse",
		filters={
			"company": company,
			"css_organizational_unit": unit_name,
			"disabled": 0,
		},
		pluck="name",
		ignore_permissions=True,
	)
	shared_warehouses = frappe.get_all(
		"CSS Warehouse Shared Unit",
		filters={
			"css_organizational_unit": unit_name,
			"parenttype": "Warehouse",
			"parentfield": "css_shared_with_units",
		},
		pluck="parent",
		ignore_permissions=True,
	)
	if shared_warehouses:
		warehouses.extend(
			frappe.get_all(
				"Warehouse",
				filters={
					"name": ["in", shared_warehouses],
					"company": company,
					"disabled": 0,
				},
				pluck="name",
				ignore_permissions=True,
			)
		)

	return sorted(set(warehouses))


def validate_warehouse_sharing(doc, method=None):
	rows = doc.get("css_shared_with_units") or []
	shared_units = [row.css_organizational_unit for row in rows]
	if not shared_units:
		return
	if len(shared_units) != len(set(shared_units)):
		frappe.throw(_("A CSS Organizational Unit can be listed only once for a Warehouse."))

	warehouse_unit = doc.get("css_organizational_unit")
	if not warehouse_unit:
		frappe.throw(_("Assign the Warehouse to a CSS Organizational Unit before sharing it."))
	if warehouse_unit in shared_units:
		frappe.throw(_("The Warehouse's assigned unit cannot also be listed as a shared unit."))

	unit_names = [warehouse_unit] + shared_units
	units = frappe.get_all(
		ORGANIZATION_DOCTYPE,
		filters={"name": ["in", unit_names]},
		fields=["name", "company", "unit_type", "is_active"],
		ignore_permissions=True,
	)
	units_by_name = {unit.name: unit for unit in units}
	warehouse_unit_doc = units_by_name.get(warehouse_unit)
	if (
		not warehouse_unit_doc
		or is_root_unit_type(warehouse_unit_doc.unit_type)
		or not warehouse_unit_doc.company
		or warehouse_unit_doc.company != doc.company
		or not warehouse_unit_doc.is_active
	):
		frappe.throw(_("Assign the Warehouse to an active unit in the same Company."))

	user = frappe.session.user
	is_admin = is_system_manager(user)
	allowed_units = set() if is_admin else get_accessible_unit_names(user)
	for unit_name in shared_units:
		unit = units_by_name.get(unit_name)
		if (
			not unit
			or is_root_unit_type(unit.unit_type)
			or not unit.company
			or unit.company != doc.company
			or not unit.is_active
		):
			frappe.throw(_("Shared units must be active units in the Warehouse's Company."))
		if not is_admin and unit_name not in allowed_units:
			frappe.throw(_("You must have access to a unit before sharing a Warehouse with it."))
