import hashlib
import hmac
import json
from copy import deepcopy

import frappe


SNAPSHOT_SCHEMA_VERSION = 1
_SYSTEM_FIELDS = {
	"doctype",
	"name",
	"owner",
	"creation",
	"modified_by",
	"parent",
	"parentfield",
	"parenttype",
	"idx",
	"_user_tags",
	"_comments",
	"_assign",
	"_liked_by",
}


def canonical_snapshot_json(payload):
	return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def snapshot_digest(payload):
	return hashlib.sha256(canonical_snapshot_json(payload).encode("utf-8")).hexdigest()


def parse_and_verify_snapshot(snapshot_json, expected_digest):
	if not snapshot_json or not expected_digest:
		raise ValueError("The approved production plan has no configuration snapshot.")
	try:
		payload = json.loads(snapshot_json)
	except (TypeError, json.JSONDecodeError) as error:
		raise ValueError("The approved production-plan configuration snapshot is invalid.") from error
	if not isinstance(payload, dict) or payload.get("schema_version") != SNAPSHOT_SCHEMA_VERSION:
		raise ValueError("The production-plan configuration snapshot version is unsupported.")
	if not hmac.compare_digest(snapshot_digest(payload), str(expected_digest)):
		raise ValueError("The production-plan configuration snapshot failed its integrity check.")
	return payload


def _business_data(value):
	if isinstance(value, dict):
		return {
			key: _business_data(item)
			for key, item in value.items()
			if key not in _SYSTEM_FIELDS and not key.startswith("__")
		}
	if isinstance(value, list):
		return [_business_data(item) for item in value]
	return value


def _read_doc(doctype, name):
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	return doc


def _snapshot_doc(doc, fields=None):
	data = _business_data(doc.as_dict())
	if fields is not None:
		data = {fieldname: data.get(fieldname) for fieldname in fields}
	return {
		"doctype": doc.doctype,
		"name": doc.name,
		"modified": str(doc.modified or ""),
		"docstatus": int(doc.docstatus or 0),
		"data": data,
	}


def _snapshot_bom(name, active=None, cache=None):
	active = active if active is not None else set()
	cache = cache if cache is not None else {}
	if name in active:
		frappe.throw(frappe._("A cycle was found while snapshotting BOM {0}.").format(name))
	if name in cache:
		return deepcopy(cache[name])
	active.add(name)
	bom = _read_doc("BOM", name)
	result = _snapshot_doc(bom)
	result["sub_boms"] = [
		_snapshot_bom(row.bom_no, active, cache)
		for row in (bom.items or [])
		if row.bom_no
	]
	active.remove(name)
	cache[name] = result
	return result


def _snapshot_quality_specifications(plan, item_codes):
	if not item_codes:
		return []
	names = frappe.get_all(
		"CSS Quality Specification",
		filters={
			"company": plan.company,
			"css_organizational_unit": plan.css_organizational_unit,
			"item_code": ["in", sorted(item_codes)],
			"docstatus": 1,
			"valid_from": ["<=", plan.planning_to_date],
			"valid_to": [">=", plan.planning_from_date],
		},
		pluck="name",
		ignore_permissions=True,
	)
	return [
		_snapshot_doc(_read_doc("CSS Quality Specification", name))
		for name in sorted(names)
	]


def _snapshot_loss_tolerances(plan):
	names = frappe.get_all(
		"CSS Loss Tolerance",
		filters={
			"company": plan.company,
			"docstatus": 1,
			"is_active": 1,
			"valid_from": ["<=", plan.planning_to_date],
			"valid_to": [">=", plan.planning_from_date],
		},
		fields=["name", "css_organizational_unit", "item_code"],
		ignore_permissions=True,
	)
	snapshots = []
	for candidate in sorted(names, key=lambda row: row.name):
		if candidate.css_organizational_unit not in (None, "", plan.css_organizational_unit):
			continue
		if candidate.item_code not in (None, "", plan.item_code):
			continue
		snapshots.append(_snapshot_doc(_read_doc("CSS Loss Tolerance", candidate.name)))
	return snapshots


def build_production_plan_snapshot(plan, routing_approval):
	company = _read_doc("Company", plan.company)
	calendar = _read_doc("CSS Production Calendar", plan.production_calendar)
	holiday_list = (
		_snapshot_doc(_read_doc("Holiday List", calendar.holiday_list))
		if calendar.holiday_list
		else None
	)
	routing_approval = (
		_read_doc("CSS Production Routing Approval", routing_approval.name)
		if hasattr(routing_approval, "name")
		else _read_doc("CSS Production Routing Approval", routing_approval)
	)
	routing = _read_doc("Routing", routing_approval.routing)

	allocation_snapshots = []
	item_codes = {plan.item_code}
	for allocation in plan.shift_allocations or []:
		pattern = _read_doc("CSS Production Shift Pattern", allocation.shift_pattern)
		capacity = _read_doc("CSS Machine Capacity Profile", allocation.capacity_profile)
		workstation = _read_doc("Workstation", allocation.workstation)
		allocation_data = _business_data(allocation.as_dict())
		if allocation_data.get("item_code"):
			item_codes.add(allocation_data["item_code"])
		allocation_snapshots.append(
			{
				"allocation": allocation_data,
				"shift_pattern": _snapshot_doc(pattern),
				"capacity_profile": _snapshot_doc(capacity),
				"workstation": _snapshot_doc(workstation),
			}
		)

	bom = _snapshot_bom(plan.bom)
	def collect_bom_items(snapshot):
		for row in snapshot["data"].get("items", []):
			if row.get("item_code"):
				item_codes.add(row["item_code"])
		for child in snapshot["sub_boms"]:
			collect_bom_items(child)

	collect_bom_items(bom)

	payload = {
		"schema_version": SNAPSHOT_SCHEMA_VERSION,
		"capture_basis": "production_plan_approval",
		"plan": {
			"name": plan.name,
			"revision": int(plan.revision or 1),
			"plan_code": plan.plan_code,
			"company": plan.company,
			"css_organizational_unit": plan.css_organizational_unit,
			"planning_from_date": plan.planning_from_date,
			"planning_to_date": plan.planning_to_date,
			"item_code": plan.item_code,
			"annual_target_qty": plan.annual_target_qty,
			"target_uom": plan.target_uom,
			"material_warehouse": plan.material_warehouse,
			"finished_goods_warehouse": plan.finished_goods_warehouse,
			"production_calendar": plan.production_calendar,
			"approved_by": plan.approved_by,
			"approved_on": plan.approved_on,
			"exception_approval_note": plan.exception_approval_note,
		},
		"company": _snapshot_doc(company, fields=("default_wip_warehouse",)),
		"bom": bom,
		"production_calendar": _snapshot_doc(calendar),
		"holiday_list": holiday_list,
		"routing_approval": _snapshot_doc(routing_approval),
		"routing": _snapshot_doc(routing),
		"shift_allocations": allocation_snapshots,
		"quality_specifications": _snapshot_quality_specifications(plan, item_codes),
		"loss_tolerances": _snapshot_loss_tolerances(plan),
	}
	return payload


def create_production_plan_snapshot(plan, routing_approval):
	payload = build_production_plan_snapshot(plan, routing_approval)
	return canonical_snapshot_json(payload), snapshot_digest(payload)
