import frappe
from frappe import _

from css_group_core.organizational_unit_types import is_root_unit_type

ORGANIZATION_DOCTYPE = "CSS Organizational Unit"
SCOPE_FIELD = "css_organizational_unit"
APP_ACCESS_ROLES = frozenset(
	{
		"CSS Core Manager",
		"CSS Core User",
		"CSS Quality Inspector",
		"CSS Quality Approver",
		"CSS Food Safety Manager",
		"CSS Food Safety User",
		"CSS Production Planner",
		"CSS Production Approver",
		"CSS Capacity Approver",
		"CSS Production Executor",
		"CSS Reconciliation Approver",
		"CSS Maintenance Planner",
		"CSS Maintenance Technician",
		"CSS Safety Officer",
		"CSS Safety Approver",
		"CSS Auditor",
		"System Manager",
	}
)

SCOPED_DOCTYPES = (
	"Asset",
	"Asset Maintenance",
	"Asset Maintenance Log",
	"Asset Repair",
	"Batch",
	"BOM",
	"CSS Manufacturing Run",
	"CSS Shift Readiness Check",
	"CSS Production Calendar",
	"CSS Machine Capacity Profile",
	"CSS Production Plan",
	"CSS Production Shift Pattern",
	"CSS Production Reconciliation",
	"CSS Maintenance Event",
	"CSS Safety Inspection",
	"CSS Safety Incident",
	"CSS Energy Reading",
	"CSS Spare Part Watch",
	"CSS Quality Specification",
	"CSS Quality Batch Disposition",
	"CSS Food Safety Control Point",
	"CSS Food Safety Monitoring",
	"Job Card",
	"Maintenance Schedule",
	"Maintenance Visit",
	"Material Request",
	"Production Plan",
	"Purchase Receipt",
	"Quality Action",
	"Quality Inspection",
	"Routing",
	"CSS Production Routing Approval",
	"Stock Entry",
	"Stock Reconciliation",
	"Warehouse",
	"Work Order",
	"Workstation",
)

SCOPED_QUERY_HOOKS = {
	"Asset": "asset_query",
	"Asset Maintenance": "asset_maintenance_query",
	"Asset Maintenance Log": "asset_maintenance_log_query",
	"Asset Repair": "asset_repair_query",
	"Batch": "batch_query",
	"BOM": "bom_query",
	"CSS Manufacturing Run": "css_manufacturing_run_query",
	"CSS Production Calendar": "css_production_calendar_query",
	"CSS Machine Capacity Profile": "css_machine_capacity_profile_query",
	"CSS Production Plan": "css_production_plan_query",
	"CSS Production Shift Pattern": "css_production_shift_pattern_query",
	"CSS Production Reconciliation": "css_production_reconciliation_query",
	"CSS Maintenance Event": "css_maintenance_event_query",
	"CSS Safety Inspection": "css_safety_inspection_query",
	"CSS Safety Incident": "css_safety_incident_query",
	"CSS Energy Reading": "css_energy_reading_query",
	"CSS Spare Part Watch": "css_spare_part_watch_query",
	"CSS Quality Specification": "css_quality_specification_query",
	"CSS Quality Batch Disposition": "css_quality_batch_disposition_query",
	"CSS Food Safety Control Point": "css_food_safety_control_point_query",
	"CSS Food Safety Monitoring": "css_food_safety_monitoring_query",
	"Job Card": "job_card_query",
	"Maintenance Schedule": "maintenance_schedule_query",
	"Maintenance Visit": "maintenance_visit_query",
	"Material Request": "material_request_query",
	"Production Plan": "production_plan_query",
	"Purchase Receipt": "purchase_receipt_query",
	"Quality Action": "quality_action_query",
	"Quality Inspection": "quality_inspection_query",
	"Routing": "routing_query",
	"CSS Production Routing Approval": "css_production_routing_approval_query",
	"Stock Entry": "stock_entry_query",
	"Stock Reconciliation": "stock_reconciliation_query",
	"Warehouse": "warehouse_query",
	"Work Order": "work_order_query",
	"Workstation": "workstation_query",
}


def has_app_permission():
	return bool(APP_ACCESS_ROLES.intersection(frappe.get_roles()))


def resolve_accessible_unit_names(units, unit_permissions, company_permissions):
	units_by_name = {unit["name"]: unit for unit in units}
	children_by_parent = {}

	for unit in units:
		parent = unit.get("parent_unit")
		if parent:
			children_by_parent.setdefault(parent, []).append(unit["name"])

	unit_roots = {
		permission["for_value"]
		for permission in unit_permissions
		if permission["for_value"] in units_by_name
	}
	allowed = unit_roots | {
		unit["name"]
		for unit in units
		if unit.get("company") and unit["company"] in company_permissions
	}
	pending = [
		child
		for permission in unit_permissions
		if not permission.get("hide_descendants")
		for child in children_by_parent.get(permission["for_value"], [])
	]

	while pending:
		name = pending.pop()
		if name in allowed or name not in units_by_name:
			continue

		allowed.add(name)
		pending.extend(children_by_parent.get(name, []))

	return allowed


def permission_applies_to_organization_unit(permission):
	applicable_for = permission.get("applicable_for")
	return not applicable_for or applicable_for == ORGANIZATION_DOCTYPE


def get_accessible_unit_names(user):
	permissions = frappe.get_all(
		"User Permission",
		filters={"user": user, "allow": "Company"},
		fields=["allow", "for_value", "applicable_for"],
		ignore_permissions=True,
	)
	permissions = [
		permission for permission in permissions if permission_applies_to_organization_unit(permission)
	]
	unit_permissions = [
		{
			"for_value": permission["css_organizational_unit"],
			"hide_descendants": permission["hide_descendants"],
		}
		for permission in frappe.get_all(
			"CSS Organizational Unit Access",
			filters={"user": user},
			fields=["css_organizational_unit", "hide_descendants"],
			ignore_permissions=True,
		)
	]
	company_permissions = {
		permission["for_value"]
		for permission in permissions
	}
	units = frappe.get_all(
		ORGANIZATION_DOCTYPE,
		fields=["name", "parent_unit", "company"],
		ignore_permissions=True,
	)

	return resolve_accessible_unit_names(units, unit_permissions, company_permissions)


def is_system_manager(user):
	return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def _scoped_document_query(doctype, user=None):
	user = user or frappe.session.user
	if is_system_manager(user):
		return None
	from css_group_core.auditor import sees_every_unit

	if sees_every_unit(user, "read"):
		return None

	names = get_accessible_unit_names(user)
	if not names:
		return f"`tab{doctype}`.`name` = ''"

	escaped_names = ", ".join(frappe.db.escape(name) for name in sorted(names))
	return f"`tab{doctype}`.`{SCOPE_FIELD}` IN ({escaped_names})"


def _query_for(doctype, user=None):
	return _scoped_document_query(doctype, user)


def asset_query(user=None):
	return _query_for("Asset", user)


def asset_maintenance_query(user=None):
	return _query_for("Asset Maintenance", user)


def asset_maintenance_log_query(user=None):
	return _query_for("Asset Maintenance Log", user)


def asset_repair_query(user=None):
	return _query_for("Asset Repair", user)


def batch_query(user=None):
	return _query_for("Batch", user)


def bom_query(user=None):
	return _query_for("BOM", user)


def css_manufacturing_run_query(user=None):
	return _query_for("CSS Manufacturing Run", user)


def css_production_calendar_query(user=None):
	return _query_for("CSS Production Calendar", user)


def css_machine_capacity_profile_query(user=None):
	return _query_for("CSS Machine Capacity Profile", user)


def css_production_plan_query(user=None):
	return _query_for("CSS Production Plan", user)


def css_production_shift_pattern_query(user=None):
	return _query_for("CSS Production Shift Pattern", user)


def css_production_reconciliation_query(user=None):
	return _query_for("CSS Production Reconciliation", user)


def css_maintenance_event_query(user=None):
	return _query_for("CSS Maintenance Event", user)


def css_safety_inspection_query(user=None):
	return _query_for("CSS Safety Inspection", user)


def css_safety_incident_query(user=None):
	return _query_for("CSS Safety Incident", user)


def css_energy_reading_query(user=None):
	return _query_for("CSS Energy Reading", user)


def css_spare_part_watch_query(user=None):
	return _query_for("CSS Spare Part Watch", user)


def job_card_query(user=None):
	return _query_for("Job Card", user)


def maintenance_schedule_query(user=None):
	return _query_for("Maintenance Schedule", user)


def maintenance_visit_query(user=None):
	return _query_for("Maintenance Visit", user)


def material_request_query(user=None):
	return _query_for("Material Request", user)


def production_plan_query(user=None):
	return _query_for("Production Plan", user)


def purchase_receipt_query(user=None):
	return _query_for("Purchase Receipt", user)


def css_quality_specification_query(user=None):
	return _query_for("CSS Quality Specification", user)


def css_quality_batch_disposition_query(user=None):
	return _query_for("CSS Quality Batch Disposition", user)


def css_food_safety_control_point_query(user=None):
	return _query_for("CSS Food Safety Control Point", user)


def css_food_safety_monitoring_query(user=None):
	return _query_for("CSS Food Safety Monitoring", user)


def quality_action_query(user=None):
	return _query_for("Quality Action", user)


def quality_inspection_query(user=None):
	return _query_for("Quality Inspection", user)


def routing_query(user=None):
	return _query_for("Routing", user)


def css_production_routing_approval_query(user=None):
	return _query_for("CSS Production Routing Approval", user)


def stock_entry_query(user=None):
	return _query_for("Stock Entry", user)


def stock_reconciliation_query(user=None):
	return _query_for("Stock Reconciliation", user)


def warehouse_query(user=None):
	return _query_for("Warehouse", user)


def work_order_query(user=None):
	return _query_for("Work Order", user)


def workstation_query(user=None):
	return _query_for("Workstation", user)


def organization_unit_query(user=None):
	user = user or frappe.session.user
	if is_system_manager(user) or "CSS Core Manager" in frappe.get_roles(user):
		return None

	names = get_accessible_unit_names(user)
	if not names:
		return "`tabCSS Organizational Unit`.`name` = ''"

	escaped_names = ", ".join(frappe.db.escape(name) for name in sorted(names))
	return f"`tabCSS Organizational Unit`.`name` IN ({escaped_names})"


def organization_unit_has_permission(doc, user=None, ptype=None):
	user = user or frappe.session.user
	if is_system_manager(user) or "CSS Core Manager" in frappe.get_roles(user):
		return True

	allowed_names = get_accessible_unit_names(user)
	if doc and doc.name in allowed_names:
		return True
	if ptype == "create" and doc and doc.parent_unit in allowed_names:
		return True

	return False


def _reviews_offline_entries(user):
	return is_system_manager(user) or "CSS Core Manager" in frappe.get_roles(user)


def offline_entry_query(user=None):
	"""A phone user sees only the entries they sent; managers see the whole inbox."""
	user = user or frappe.session.user
	if _reviews_offline_entries(user):
		return None
	return f"`tabCSS Offline Entry`.`owner` = {frappe.db.escape(user)}"


def offline_entry_has_permission(doc, user=None, ptype=None):
	"""Entries arrive only through submit_offline_entries (which checks and cleans them), never by creating
	the record directly, and a phone user can read only their own."""
	user = user or frappe.session.user
	if _reviews_offline_entries(user):
		return True
	if ptype == "create":
		return False
	return doc.get("owner") == user


def validate_independent_approval(doc, method=None):
	"""The person who prepared a record cannot also approve it. Administrator is the break-glass account."""
	user = frappe.session.user
	if user == "Administrator":
		return
	if not doc.get("approved_by"):
		frappe.throw(_("Name the person who approved this before submitting."))
	if doc.approved_by == doc.owner or user == doc.owner:
		frappe.throw(_("The approver must be a different person from the one who prepared it."))
	if user != doc.approved_by:
		frappe.throw(_("Only the named approver can submit this record."))


def scoped_document_has_permission(doc, user=None, ptype=None):
	if doc is None:
		return None

	user = user or frappe.session.user
	if is_system_manager(user):
		return True
	from css_group_core.auditor import sees_every_unit

	if sees_every_unit(user, ptype):
		return True

	if doc.get(SCOPE_FIELD) in get_accessible_unit_names(user):
		return True

	return False


def _get_linked_scoped_records(doc):
	linked_records = set()

	for field in doc.meta.fields:
		if field.fieldtype == "Link" and field.options in SCOPED_DOCTYPES:
			if value := doc.get(field.fieldname):
				linked_records.add((field.options, value))
		elif field.fieldtype == "Dynamic Link":
			linked_doctype = doc.get(field.options)
			if linked_doctype in SCOPED_DOCTYPES:
				if value := doc.get(field.fieldname):
					linked_records.add((linked_doctype, value))
		elif field.fieldtype == "Table":
			for row in doc.get(field.fieldname) or []:
				for child_field in frappe.get_meta(field.options).fields:
					if child_field.fieldtype == "Link" and child_field.options in SCOPED_DOCTYPES:
						if value := row.get(child_field.fieldname):
							linked_records.add((child_field.options, value))
					elif child_field.fieldtype == "Dynamic Link":
						linked_doctype = row.get(child_field.options)
						if linked_doctype in SCOPED_DOCTYPES:
							if value := row.get(child_field.fieldname):
								linked_records.add((linked_doctype, value))

	return linked_records


def inherit_operational_unit(doc, method=None):
	if doc.doctype not in SCOPED_DOCTYPES or doc.get(SCOPE_FIELD):
		return

	linked_units = {
		unit
		for doctype, name in _get_linked_scoped_records(doc)
		if (unit := frappe.db.get_value(doctype, name, SCOPE_FIELD))
	}
	if len(linked_units) > 1:
		frappe.throw(_("Linked records belong to different CSS Organizational Units."))
	if linked_units:
		doc.set(SCOPE_FIELD, next(iter(linked_units)))


def validate_operational_document(doc, method=None):
	if doc.doctype not in SCOPED_DOCTYPES:
		return

	user = frappe.session.user
	is_admin = is_system_manager(user)
	unit_name = doc.get(SCOPE_FIELD)
	if not unit_name:
		if is_admin:
			return
		frappe.throw(_("Select a CSS Organizational Unit before saving this record."))

	unit = frappe.db.get_value(
		ORGANIZATION_DOCTYPE,
		unit_name,
		["company", "unit_type", "is_active"],
		as_dict=True,
	)
	if not unit or is_root_unit_type(unit.unit_type) or not unit.company:
		frappe.throw(_("Select a valid non-Group CSS Organizational Unit."))

	company = doc.get("company")
	if company and company != unit.company:
		frappe.throw(_("The organizational unit must belong to the same Company as this record."))

	if is_admin:
		return
	if not unit.is_active:
		frappe.throw(_("Inactive organizational units cannot be used for new or changed records."))

	allowed_names = get_accessible_unit_names(user)
	if unit_name not in allowed_names:
		frappe.throw(_("You do not have access to the selected CSS Organizational Unit."))
	if doc.get_doc_before_save() and doc.has_value_changed(SCOPE_FIELD):
		frappe.throw(_("Only a System Manager can reassign a record to another organizational unit."))

	for linked_doctype, linked_name in _get_linked_scoped_records(doc):
		linked_unit = frappe.db.get_value(linked_doctype, linked_name, SCOPE_FIELD)
		if not linked_unit:
			frappe.throw(
				_("Linked {0} {1} must be assigned to a CSS Organizational Unit first.").format(
					_(linked_doctype), linked_name
				)
			)
		if linked_unit not in allowed_names:
			frappe.throw(
				_("You do not have access to linked {0} {1}.").format(_(linked_doctype), linked_name)
			)
		linked_company = frappe.db.get_value(ORGANIZATION_DOCTYPE, linked_unit, "company")
		if linked_company and linked_company != unit.company:
			frappe.throw(_("Linked records must belong to the same Company."))


def validate_manufacturing_source_cancellation(doc, method=None):
	if doc.doctype == "Work Order":
		run = frappe.db.exists(
			"CSS Manufacturing Run",
			{"work_order": doc.name, "docstatus": 1},
		)
	elif doc.doctype == "Job Card":
		run = frappe.db.exists(
			"CSS Manufacturing Run",
			{"job_card": doc.name, "docstatus": 1},
		)
	elif doc.doctype == "Stock Entry":
		run = frappe.db.sql(
			"""
			SELECT run.name
			FROM `tabCSS Manufacturing Run` run
			INNER JOIN `tabCSS Manufacturing Run Stock Entry` source
				ON source.parent = run.name
			WHERE run.docstatus = 1 AND source.stock_entry = %s
			LIMIT 1
			""",
			doc.name,
		)
		run = run[0][0] if run else None
	else:
		return

	if run:
		frappe.throw(
			_("Cancel submitted CSS Manufacturing Run {0} before cancelling this source record.").format(
				run
			)
		)
