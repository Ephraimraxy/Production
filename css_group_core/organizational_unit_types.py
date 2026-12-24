import frappe
from frappe import _

DEFAULT_UNIT_TYPES = (
	{
		"name": "Group",
		"is_root_type": 1,
		"is_company_type": 0,
		"allowed_parent_types": (),
	},
	{
		"name": "Company",
		"is_root_type": 0,
		"is_company_type": 1,
		"allowed_parent_types": ("Group",),
	},
	{
		"name": "Factory",
		"is_root_type": 0,
		"is_company_type": 0,
		"allowed_parent_types": ("Company",),
	},
	{
		"name": "Department",
		"is_root_type": 0,
		"is_company_type": 0,
		"allowed_parent_types": ("Company", "Factory", "Department"),
	},
	{
		"name": "Production Unit",
		"is_root_type": 0,
		"is_company_type": 0,
		"allowed_parent_types": ("Factory", "Department"),
	},
	{
		"name": "Production Line",
		"is_root_type": 0,
		"is_company_type": 0,
		"allowed_parent_types": ("Production Unit",),
	},
)


def is_root_unit_type(type_name):
	if not type_name:
		return False

	is_root = frappe.db.get_value(
		"CSS Organizational Unit Type",
		type_name,
		"is_root_type",
	)
	if is_root is None:
		frappe.throw(_("The organizational unit type {0} is not configured.").format(type_name))
	return bool(is_root)


def ensure_default_unit_types():
	if not frappe.db.exists("DocType", "CSS Organizational Unit Type"):
		frappe.throw(_("The CSS Organizational Unit Type DocType must be synchronized before setup."))

	for unit_type in DEFAULT_UNIT_TYPES:
		if frappe.db.exists("CSS Organizational Unit Type", unit_type["name"]):
			continue

		has_self_parent = unit_type["name"] in unit_type["allowed_parent_types"]
		frappe.get_doc(
			{
				"doctype": "CSS Organizational Unit Type",
				"unit_type_name": unit_type["name"],
				"is_root_type": unit_type["is_root_type"],
				"is_company_type": unit_type["is_company_type"],
				"is_active": 1,
				"allowed_parent_types": [
					{"parent_unit_type": parent_type}
					for parent_type in unit_type["allowed_parent_types"]
				],
			}
		).insert(ignore_permissions=True, ignore_links=has_self_parent)
