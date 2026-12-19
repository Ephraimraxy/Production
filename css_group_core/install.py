import frappe

INSERT_AFTER = {
	"Asset": "company",
	"Asset Maintenance": "company",
	"Asset Maintenance Log": "asset_maintenance",
	"Asset Repair": "company",
	"BOM": "company",
	"CSS Production Calendar": "company",
	"CSS Machine Capacity Profile": "company",
	"CSS Production Plan": "company",
	"CSS Production Shift Pattern": "company",
	"Job Card": "company",
	"Maintenance Schedule": "company",
	"Maintenance Visit": "company",
	"Material Request": "company",
	"Production Plan": "company",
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


def after_migrate():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	for role_name in (
		"CSS Production Planner",
		"CSS Production Approver",
		"CSS Capacity Approver",
		"CSS Production Executor",
		"CSS Reconciliation Approver",
	):
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc(
				{
					"doctype": "Role",
					"role_name": role_name,
					"desk_access": 1,
				}
			).insert(ignore_permissions=True)

	create_custom_fields(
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
		}
		| {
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
				}
			],
		},
		update=True,
	)
