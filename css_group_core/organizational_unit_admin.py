import frappe
from frappe import _

from css_group_core.permissions import SCOPED_DOCTYPES

STRUCTURAL_FIELDS = ("unit_name", "unit_type", "parent_unit", "company", "is_active")
ADMIN_ROLES = {"System Manager", "CSS Core Manager"}


def validate_change_reason(doc):
	if doc.is_new():
		return

	before = doc.get_doc_before_save()
	if not before:
		return
	if not any(before.get(field) != doc.get(field) for field in STRUCTURAL_FIELDS):
		return
	if not (doc.change_reason or "").strip():
		frappe.throw(_("Record a change reason before changing organizational structure or status."))
	if doc.change_reason == before.change_reason:
		frappe.throw(_("Enter a new change reason for each organizational structure change."))


def get_change_impact(unit_name, proposed_parent=None):
	roles = set(frappe.get_roles())
	if not roles.intersection(ADMIN_ROLES):
		frappe.throw(
			_("Only CSS Core Managers and System Managers can preview configuration impact."),
			frappe.PermissionError,
		)

	unit = frappe.get_doc("CSS Organizational Unit", unit_name)
	unit.check_permission("write")

	units = frappe.get_all(
		"CSS Organizational Unit",
		fields=["name", "unit_name", "parent_unit"],
		ignore_permissions=True,
	)
	children_by_parent = {}
	for row in units:
		if row.parent_unit:
			children_by_parent.setdefault(row.parent_unit, []).append(row.name)

	subtree = {unit_name}
	pending = [unit_name]
	while pending:
		current = pending.pop()
		for child in children_by_parent.get(current, []):
			if child not in subtree:
				subtree.add(child)
				pending.append(child)

	counts = {}
	total_records = 0
	for doctype in SCOPED_DOCTYPES:
		if not frappe.get_meta(doctype).has_field("css_organizational_unit"):
			continue
		count = frappe.db.count(
			doctype,
			{"css_organizational_unit": ["in", sorted(subtree)]},
		)
		if count:
			counts[doctype] = count
			total_records += count

	access_count = frappe.db.count(
		"CSS Organizational Unit Access",
		{"css_organizational_unit": ["in", sorted(subtree)]},
	)
	shared_warehouse_count = frappe.db.count(
		"CSS Warehouse Shared Unit",
		{
			"css_organizational_unit": ["in", sorted(subtree)],
			"parenttype": "Warehouse",
			"parentfield": "css_shared_with_units",
		},
	)
	parent_label = None
	if proposed_parent:
		parent_label = frappe.db.get_value(
			"CSS Organizational Unit",
			proposed_parent,
			"unit_name",
		)

	return {
		"unit_name": unit.unit_name,
		"current_parent": unit.parent_unit,
		"proposed_parent": proposed_parent,
		"proposed_parent_label": parent_label,
		"subtree_unit_count": len(subtree),
		"scoped_record_counts": counts,
		"scoped_record_total": total_records,
		"user_access_assignments": access_count,
		"warehouse_shares": shared_warehouse_count,
		"historical_records_unchanged": True,
	}


@frappe.whitelist()
def preview_change_impact(unit_name, proposed_parent=None):
	return get_change_impact(unit_name, proposed_parent)
