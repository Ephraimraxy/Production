"""Editable approval policy.

CSS Policy Settings holds a table: for each kind of record, which role approves it and who it escalates to after how
long. The defaults are proposals so that management has something concrete to react to. Press "Switch on approval
rules" and the system creates the real Approval Workflow Rules from the table. Editing the table later and pressing
the button again adds rules for new or changed rows; it never silently rewrites a rule that is already active.
"""

import frappe
from frappe import _
from frappe.utils import add_months, nowdate

from css_group_core.approvals import APPROVAL_DOCTYPES, get_active_approval_rule
from css_group_core.organizational_unit_admin import ADMIN_ROLES

DEFAULT_ROWS = (
	("CSS Production Plan", "CSS Production Approver", "CSS Core Manager", 24, "A plan commits machines, people and materials, so a named approver signs it and a manager steps in after a day."),
	("CSS Production Routing Approval", "CSS Production Approver", "CSS Core Manager", 24, "Routing decides which machines a product runs on."),
	("CSS Machine Capacity Profile", "CSS Capacity Approver", "CSS Core Manager", 48, "Machine rates drive OEE, so they need a second pair of eyes."),
	("CSS Quality Specification", "CSS Quality Approver", "CSS Core Manager", 48, "Quality limits decide what is released."),
	("CSS Quality Batch Disposition", "CSS Quality Approver", "CSS Core Manager", 8, "A held batch should not wait long."),
	("CSS Food Safety Control Point", "CSS Food Safety Manager", "CSS Core Manager", 48, "Control points protect consumers."),
	("CSS Loss Tolerance", "CSS Core Manager", "System Manager", 48, "The tolerance decides when loss is an exception, so only a manager changes it."),
	("CSS Substitution Approval", "CSS Core Manager", "System Manager", 24, "Using a substitute material changes the product."),
)


def validate_rows(doc):
	seen = set()
	for row in doc.get("rows") or []:
		if row.reference_doctype not in APPROVAL_DOCTYPES:
			frappe.throw(_("Row {0}: this record type cannot have an approval rule.").format(row.idx))
		if row.reference_doctype in seen and row.is_enabled:
			frappe.throw(_("Row {0}: {1} appears twice. Keep one row per record type.").format(row.idx, row.reference_doctype))
		if row.is_enabled:
			seen.add(row.reference_doctype)
		hours = int(row.escalation_after_hours or 0)
		if hours < 0:
			frappe.throw(_("Row {0}: hours cannot be negative.").format(row.idx))
		if bool(hours) != bool(row.escalation_role):
			frappe.throw(_("Row {0}: set both the escalation role and the hours, or leave both empty.").format(row.idx))
	if int(doc.get("valid_months") or 0) < 1:
		frappe.throw(_("Rules must stay valid for at least one month."))


def _default_company():
	return frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name", order_by="creation asc")


def ensure_default_policy():
	"""Fill the policy table once, on a site that has none. Never touches a table someone has edited."""
	if not frappe.db.exists("DocType", "CSS Policy Settings"):
		return 0
	settings = frappe.get_doc("CSS Policy Settings")
	if settings.get("rows"):
		return 0
	for ref, role, esc, hours, why in DEFAULT_ROWS:
		if not frappe.db.exists("Role", role) or not frappe.db.exists("Role", esc):
			continue
		settings.append("rows", {"reference_doctype": ref, "approval_role": role, "escalation_role": esc,
			"escalation_after_hours": hours, "is_enabled": 1, "why": why})
	if not settings.company:
		settings.company = _default_company()
	settings.flags.ignore_permissions = True
	settings.save()
	return len(settings.rows)


def _require_manager():
	if frappe.session.user != "Administrator" and not set(frappe.get_roles()).intersection(ADMIN_ROLES):
		frappe.throw(_("Only CSS Core Managers and System Managers can change approval policy."), frappe.PermissionError)


@frappe.whitelist()
def get_policy_status():
	"""For each row: is an active rule already in force for it?"""
	_require_manager()
	settings = frappe.get_doc("CSS Policy Settings")
	company = settings.company
	out = []
	for row in settings.rows:
		rule = get_active_approval_rule(row.reference_doctype, company, None) if company else None
		out.append({"reference_doctype": row.reference_doctype, "enabled": bool(row.is_enabled), "active_rule": rule.name if rule else None,
			"matches": bool(rule and rule.approval_role == row.approval_role
				and (rule.escalation_role or "") == (row.escalation_role or "")
				and int(rule.escalation_after_hours or 0) == int(row.escalation_after_hours or 0))})
	return out


@frappe.whitelist()
def apply_policy():
	"""Create the approval rules the table describes. Returns what was created, left alone, and what needs a second manager."""
	_require_manager()
	settings = frappe.get_doc("CSS Policy Settings")
	if not settings.company:
		frappe.throw(_("Choose the company these rules are for."))
	today, until = nowdate(), add_months(nowdate(), int(settings.valid_months or 12))
	result = {"created": [], "waiting_for_second_manager": [], "already_active": [], "skipped": []}
	for row in settings.rows:
		if not row.is_enabled:
			result["skipped"].append(row.reference_doctype)
			continue
		if get_active_approval_rule(row.reference_doctype, settings.company, None):
			result["already_active"].append(row.reference_doctype)
			continue
		code = "POL-" + frappe.scrub(row.reference_doctype.replace("CSS ", "")).upper()[:30] + "-" + today.replace("-", "")
		rule = frappe.get_doc({"doctype": "CSS Approval Workflow Rule", "rule_code": code, "reference_doctype": row.reference_doctype,
			"company": settings.company, "approval_role": row.approval_role,
			"escalation_role": row.escalation_role if row.escalation_after_hours else None,
			"escalation_after_hours": int(row.escalation_after_hours or 0), "valid_from": today, "valid_to": until})
		rule.insert()
		try:
			rule.submit()
			result["created"].append(row.reference_doctype)
		except frappe.ValidationError:
			# the maker cannot also be the checker: a different manager activates it from the rule's own page
			result["waiting_for_second_manager"].append({"doctype": row.reference_doctype, "rule": rule.name})
	return result
