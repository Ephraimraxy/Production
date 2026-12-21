import frappe

INSERT_AFTER = {
	"Asset": "company",
	"Asset Maintenance": "company",
	"Asset Maintenance Log": "asset_maintenance",
	"Asset Repair": "company",
	"BOM": "company",
	"Batch": "item",
	"CSS Production Calendar": "company",
	"CSS Machine Capacity Profile": "company",
	"CSS Production Plan": "company",
	"CSS Production Shift Pattern": "company",
	"Job Card": "company",
	"Maintenance Schedule": "company",
	"Maintenance Visit": "company",
	"Material Request": "company",
	"Production Plan": "company",
	"Purchase Receipt": "company",
	"Quality Action": "status",
	"Quality Inspection": "company",
	"Routing": "routing_name",
	"Stock Entry": "company",
	"Stock Reconciliation": "company",
	"Warehouse": "company",
	"Work Order": "company",
	"Workstation": "workstation_type",
}


def before_install():
	for role_name in ("CSS Core Manager", "CSS Core User"):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc(
				{
					"doctype": "Role",
					"role_name": role_name,
					"desk_access": 1,
				}
			).insert(ignore_permissions=True)


def merge_custom_fields(*field_maps):
	"""Merge several {doctype: [field, ...]} maps by concatenating each doctype's field list.

	A plain dict union (`|`) silently replaces a doctype's list, which previously dropped the
	``css_organizational_unit`` field from Production Plan, Work Order, Quality Action and
	Quality Inspection on a fresh install. Duplicate fieldnames within a doctype are rejected.
	"""
	merged = {}
	for field_map in field_maps:
		for doctype, fields in field_map.items():
			bucket = merged.setdefault(doctype, [])
			existing = {field["fieldname"] for field in bucket}
			for field in fields:
				if field["fieldname"] in existing:
					raise ValueError(f"Duplicate custom field {field['fieldname']} for {doctype}.")
				existing.add(field["fieldname"])
				bucket.append(field)
	return merged


def after_migrate():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	for role_name in (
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
		"CSS Attendance Feed",
	):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc(
				{
					"doctype": "Role",
					"role_name": role_name,
					"desk_access": 1,
				}
			).insert(ignore_permissions=True)

	ensure_quality_role_permissions()
	from css_group_core.downtime_reasons import ensure_downtime_reasons

	ensure_downtime_reasons()

	create_custom_fields(
		merge_custom_fields(
		{
			doctype: [
				{
					"fieldname": "css_organizational_unit",
					"label": "CSS Organizational Unit",
					"fieldtype": "Link",
					"options": "CSS Organizational Unit",
					"insert_after": insert_after,
					"in_list_view": 1,
					"in_standard_filter": 1,
					"allow_on_submit": 1,
				}
			]
			for doctype, insert_after in INSERT_AFTER.items()
		},
		{
			"Production Plan": [
				{
					"fieldname": "css_production_plan",
					"label": "CSS Production Plan",
					"fieldtype": "Link",
					"options": "CSS Production Plan",
					"insert_after": "css_organizational_unit",
					"read_only": 1,
					"no_copy": 1,
				}
			],
			"Work Order": [
				{
					"fieldname": "css_production_plan",
					"label": "CSS Production Plan",
					"fieldtype": "Link",
					"options": "CSS Production Plan",
					"insert_after": "css_organizational_unit",
					"read_only": 1,
					"no_copy": 1,
					"unique": 1,
				},
				{
					"fieldname": "css_routing_approval",
					"label": "CSS Production Routing Approval",
					"fieldtype": "Link",
					"options": "CSS Production Routing Approval",
					"insert_after": "css_production_plan",
					"read_only": 1,
					"no_copy": 1,
				},
			],
			"Quality Action": [
				{
					"fieldname": "css_quality_inspection",
					"label": "CSS Quality Inspection",
					"fieldtype": "Link",
					"options": "Quality Inspection",
					"insert_after": "feedback",
					"in_list_view": 1,
					"in_standard_filter": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "css_food_safety_monitoring",
					"label": "CSS Food Safety Monitoring",
					"fieldtype": "Link",
					"options": "CSS Food Safety Monitoring",
					"insert_after": "css_quality_inspection",
					"in_list_view": 1,
					"in_standard_filter": 1,
					"no_copy": 1,
				}
			],
			"Asset": [
				{"fieldname": "css_equipment_code", "label": "CSS Equipment Code", "fieldtype": "Data",
					"insert_after": "css_organizational_unit", "unique": 1, "in_standard_filter": 1,
					"description": "Unique code, for example CSS-FM-MCH-001."},
				{"fieldname": "css_manufacturer", "label": "Manufacturer", "fieldtype": "Data",
					"insert_after": "css_equipment_code"},
				{"fieldname": "css_warranty_expiry", "label": "Warranty Expiry", "fieldtype": "Date",
					"insert_after": "css_manufacturer"},
				{"fieldname": "css_expected_lifespan_years", "label": "Expected Lifespan (years)", "fieldtype": "Float",
					"insert_after": "css_warranty_expiry"},
				{"fieldname": "css_replacement_interval_years", "label": "Replacement Interval (years)", "fieldtype": "Float",
					"insert_after": "css_expected_lifespan_years"},
			],
			"Item": [
				{"fieldname": "css_pack_size", "label": "Pack Size", "fieldtype": "Data", "insert_after": "item_name"},
				{"fieldname": "css_units_per_pack", "label": "Units Per Pack", "fieldtype": "Int", "insert_after": "css_pack_size"},
				{"fieldname": "css_market_status", "label": "Market Status", "fieldtype": "Select",
					"options": "\nActive\nSlow Moving\nSeasonal\nDiscontinued", "insert_after": "css_units_per_pack"},
			],
			"Quality Inspection": [
				{
					"fieldname": "css_quality_specification",
					"label": "CSS Quality Specification",
					"fieldtype": "Link",
					"options": "CSS Quality Specification",
					"insert_after": "company",
					"in_list_view": 1,
					"in_standard_filter": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "css_inspection_evidence",
					"label": "CSS Inspection Evidence",
					"fieldtype": "Attach",
					"insert_after": "css_quality_specification",
					"no_copy": 1,
				},
			],
		},
		),
		update=True,
	)


def ensure_quality_role_permissions():
	from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
	from frappe.permissions import add_permission, update_permission_property

	permissions = {
		"Batch": {
			"CSS Core Manager": {"read": 1},
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
			"CSS Food Safety User": {"read": 1},
		},
		"CSS Manufacturing Run": {
			"CSS Core Manager": {"read": 1},
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
			"CSS Food Safety User": {"read": 1},
		},
		"Stock Entry": {
			"CSS Core Manager": {"read": 1},
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
			"CSS Food Safety User": {"read": 1},
		},
		"Purchase Receipt": {
			"CSS Core Manager": {"read": 1},
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
			"CSS Food Safety User": {"read": 1},
		},
		"Work Order": {
			"CSS Core Manager": {"read": 1},
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
			"CSS Food Safety User": {"read": 1},
		},
		"Job Card": {
			"CSS Core Manager": {"read": 1},
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
			"CSS Food Safety User": {"read": 1},
		},
		"Quality Inspection": {
			"CSS Quality Inspector": {
				"read": 1,
				"write": 1,
				"create": 1,
				"submit": 1,
			},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
		},
		"Quality Inspection Template": {
			"CSS Quality Inspector": {"read": 1},
			"CSS Quality Approver": {"read": 1},
			"CSS Food Safety Manager": {"read": 1},
		},
		"Quality Action": {
			"CSS Quality Inspector": {"read": 1, "write": 1, "create": 1},
			"CSS Quality Approver": {"read": 1, "write": 1, "create": 1},
			"CSS Food Safety User": {"read": 1, "write": 1, "create": 1},
			"CSS Food Safety Manager": {"read": 1, "write": 1, "create": 1},
		},
	}

	for doctype, role_permissions in permissions.items():
		for role, properties in role_permissions.items():
			if not frappe.db.exists(
				"Custom DocPerm",
				{"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0},
			):
				add_permission(doctype, role, ptype="read")

			for property_name, value in properties.items():
				update_permission_property(
					doctype,
					role,
					0,
					property_name,
					value,
					validate=False,
				)

		validate_permissions_for_doctype(doctype)
