import frappe
from frappe import _
from frappe.utils import getdate


def get_approved_routing_for_plan(plan):
	bom = frappe.get_doc("BOM", plan.bom)
	bom.check_permission("read")
	if not bom.with_operations or not bom.routing:
		frappe.throw(_("The BOM must use an approved ERPNext Routing before plan approval."))

	approvals = frappe.get_list(
		"CSS Production Routing Approval",
		filters={
			"routing": bom.routing,
			"company": plan.company,
			"css_organizational_unit": plan.css_organizational_unit,
			"docstatus": 1,
			"valid_from": ["<=", getdate(plan.planning_from_date)],
			"valid_to": [">=", getdate(plan.planning_to_date)],
		},
		fields=["name"],
		limit_page_length=2,
	)
	if len(approvals) != 1:
		frappe.throw(
			_(
				"Exactly one submitted Routing Approval must cover the plan's full date range, Company and production unit."
			)
		)

	approval = frappe.get_doc("CSS Production Routing Approval", approvals[0].name)
	approval.check_permission("read")
	approval.validate_routing()
	routing = frappe.get_doc("Routing", approval.routing)
	routing.check_permission("read")
	if _routing_operation_signatures(bom.operations) != _routing_operation_signatures(
		routing.operations
	):
		frappe.throw(_("The BOM operation rows must match its approved ERPNext Routing."))
	return approval


def validate_work_order_routing(doc, method=None):
	if not doc.css_production_plan:
		return

	plan = frappe.get_doc("CSS Production Plan", doc.css_production_plan)
	plan.check_permission("read")
	if plan.docstatus != 1:
		frappe.throw(_("The linked CSS Production Plan must remain submitted."))
	approval = get_approved_routing_for_plan(plan)
	if doc.css_routing_approval != approval.name:
		frappe.throw(_("The Work Order must retain its approved Routing reference."))
	if (
		doc.company != plan.company
		or doc.css_organizational_unit != plan.css_organizational_unit
		or doc.bom_no != plan.bom
		or doc.production_item != plan.item_code
		or doc.production_plan != plan.erpnext_production_plan
		or abs(float(doc.qty or 0) - float(plan.scheduled_qty or 0)) > 0.000001
		or plan.css_routing_approval != approval.name
	):
		frappe.throw(_("The Work Order references or quantities differ from its approved plan."))

	bom = frappe.get_doc("BOM", plan.bom)
	bom.check_permission("read")
	expected = [_operation_identity(row) for row in bom.operations]
	actual = [_operation_identity(row) for row in doc.operations or []]
	if not expected or actual != expected:
		frappe.throw(_("Work Order operations must match the approved BOM operation sequence."))


def validate_job_card_routing(doc, method=None):
	work_order = frappe.get_doc("Work Order", doc.work_order)
	work_order.check_permission("read")
	if not work_order.css_production_plan:
		return

	plan = frappe.get_doc("CSS Production Plan", work_order.css_production_plan)
	plan.check_permission("read")
	approval = get_approved_routing_for_plan(plan)
	if work_order.css_routing_approval != approval.name:
		frappe.throw(_("The Job Card's Work Order must retain its approved Routing reference."))
	if not doc.operation_id:
		frappe.throw(_("A Job Card must link to its Work Order operation."))

	operation = frappe.db.get_value(
		"Work Order Operation",
		doc.operation_id,
		["parent", "operation", "workstation"],
		as_dict=True,
	)
	if (
		not operation
		or operation.parent != work_order.name
		or operation.operation != doc.operation
		or operation.workstation != doc.workstation
	):
		frappe.throw(_("The Job Card Operation and Workstation must match its linked Work Order operation."))


def _operation_identity(row):
	return (
		row.operation,
		int(row.sequence_id or 0),
		row.workstation_type or "",
		row.workstation or "",
	)


def _routing_operation_signatures(operations):
	return [
		(
			row.operation,
			int(row.sequence_id or 0),
			row.workstation_type or "",
			row.workstation or "",
			float(row.time_in_mins or 0),
			float(row.batch_size or 0),
			bool(row.fixed_time),
		)
		for row in operations or []
	]


def validate_routing_not_approved(doc, method=None):
	before = doc.get_doc_before_save()
	if not before:
		return
	if not frappe.db.exists(
		"CSS Production Routing Approval",
		{"routing": doc.name, "docstatus": 1},
	):
		return
	if (
		before.routing_name != doc.routing_name
		or before.disabled != doc.disabled
		or before.css_organizational_unit != doc.css_organizational_unit
	):
		frappe.throw(_("A Routing with a submitted approval is locked; create a new Routing revision."))
	if _routing_rows(before) != _routing_rows(doc):
		frappe.throw(_("A Routing with a submitted approval is locked; create a new Routing revision."))


def _routing_rows(routing):
	fields = (
		"operation",
		"sequence_id",
		"workstation_type",
		"workstation",
		"time_in_mins",
		"fixed_time",
		"batch_size",
		"is_subcontracted",
		"finished_good",
		"finished_good_qty",
		"is_final_finished_good",
		"skip_material_transfer",
		"backflush_from_wip_warehouse",
		"source_warehouse",
		"wip_warehouse",
		"fg_warehouse",
		"quality_inspection_required",
		"quality_inspection_template",
		"description",
	)
	return [tuple(row.get(field) for field in fields) for row in routing.operations or []]
