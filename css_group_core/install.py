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


CSS_ROLES = (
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
	"CSS Auditor",
)


def before_install():
	for role_name in ("CSS Core Manager", "CSS Core User", "CSS Auditor"):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc(
				{
					"doctype": "Role",
					"role_name": role_name,
					"desk_access": 1,
				}
			).insert(ignore_permissions=True)


def before_migrate():
	if not frappe.db.exists("Role", "CSS Auditor"):
		frappe.get_doc({"doctype": "Role", "role_name": "CSS Auditor", "desk_access": 1}).insert(ignore_permissions=True)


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


def migrate_organizational_unit_user_permissions():
	from collections import defaultdict

	from css_group_core.permissions import ORGANIZATION_DOCTYPE

	legacy_permissions = frappe.get_all(
		"User Permission",
		filters={"allow": ORGANIZATION_DOCTYPE},
		fields=["name", "user", "for_value", "applicable_for", "hide_descendants"],
		ignore_permissions=True,
	)
	permissions_by_assignment = defaultdict(list)
	for permission in legacy_permissions:
		if permission.applicable_for not in (None, "", ORGANIZATION_DOCTYPE):
			continue
		permissions_by_assignment[(permission.user, permission.for_value)].append(permission)

	migrated = 0
	for (user, unit), permissions in permissions_by_assignment.items():
		existing = frappe.get_all(
			"CSS Organizational Unit Access",
			filters={"user": user, "css_organizational_unit": unit},
			fields=["name", "hide_descendants"],
			limit=1,
			ignore_permissions=True,
		)
		legacy_includes_descendants = any(
			not permission.hide_descendants for permission in permissions
		)
		if existing:
			assignment = frappe.get_doc("CSS Organizational Unit Access", existing[0].name)
			assignment.hide_descendants = int(
				bool(assignment.hide_descendants) and not legacy_includes_descendants
			)
			assignment.save(ignore_permissions=True)
		else:
			frappe.get_doc(
				{
					"doctype": "CSS Organizational Unit Access",
					"user": user,
					"css_organizational_unit": unit,
					"hide_descendants": int(not legacy_includes_descendants),
				}
			).insert(ignore_permissions=True)

		for permission in permissions:
			frappe.delete_doc(
				"User Permission",
				permission.name,
				force=True,
				ignore_permissions=True,
			)
			migrated += 1

	return migrated


def after_migrate():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	from css_group_core.permissions import SCOPED_DOCTYPES, SCOPE_FIELD
	from css_group_core.organizational_unit_types import ensure_default_unit_types
	from css_group_core.branding import configure_css_branding

	configure_css_branding()

	ensure_default_unit_types()
	from css_group_core.org_history import ensure_baseline

	ensure_baseline()
	from css_group_core.rule_history import ensure_baseline as ensure_rule_baseline

	ensure_rule_baseline()
	from css_group_core.kpi_definitions import ensure_default_kpis

	ensure_default_kpis()
	from css_group_core.policy import ensure_default_policy

	ensure_default_policy()
	from css_group_core.release_readiness import ensure_default as ensure_release_checklist

	ensure_release_checklist()
	for role_name in CSS_ROLES:
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc(
				{
					"doctype": "Role",
					"role_name": role_name,
					"desk_access": 1,
				}
			).insert(ignore_permissions=True)

	ensure_quality_role_permissions()
	from css_group_core.auditor import ensure_auditor_permissions

	ensure_auditor_permissions()
	from css_group_core.downtime_reasons import ensure_downtime_reasons

	if frappe.conf.get("css_load_starter_data"):
		# optional: set "css_load_starter_data": 1 in site_config.json to load the starter pack on every migrate
		from css_group_core.starter_setup import _default_company, load_starter_data

		# a migrate must never fail because the Company is not created yet; it is simply skipped until it is
		if _default_company():
			load_starter_data(commit=False)

	ensure_downtime_reasons()
	migrate_organizational_unit_user_permissions()

	scope_fields = {}
	for doctype in SCOPED_DOCTYPES:
		meta = frappe.get_meta(doctype)
		custom_field_exists = frappe.db.exists(
			"Custom Field", {"dt": doctype, "fieldname": SCOPE_FIELD}
		)
		if meta.has_field(SCOPE_FIELD) and not custom_field_exists:
			continue

		scope_fields[doctype] = [
			{
				"fieldname": SCOPE_FIELD,
				"label": "CSS Organizational Unit",
				"fieldtype": "Link",
				"options": "CSS Organizational Unit",
				"insert_after": INSERT_AFTER.get(
					doctype,
					"company" if meta.has_field("company") else meta.fields[-1].fieldname,
				),
				"in_list_view": 1,
				"in_standard_filter": 1,
				"allow_on_submit": 1,
				"ignore_user_permissions": 0,
			}
		]

	create_custom_fields(
		merge_custom_fields(
		scope_fields,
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
			"Warehouse": [
				{
					"fieldname": "css_shared_with_units",
					"label": "Shared with CSS Organizational Units",
					"fieldtype": "Table",
					"options": "CSS Warehouse Shared Unit",
					"insert_after": "css_organizational_unit",
					"description": (
						"Units listed here may include this Warehouse's stock in Spare Part Watch "
						"calculations within the same Company."
					),
					"no_copy": 1,
				}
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
