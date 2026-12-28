import frappe
from frappe import _
from frappe.utils import add_to_date, getdate, now_datetime, nowdate

from css_group_core.permissions import get_accessible_unit_names, is_system_manager


APPROVAL_DOCTYPES = (
	"CSS Food Safety Control Point",
	"CSS Loss Tolerance",
	"CSS Machine Capacity Profile",
	"CSS Production Plan",
	"CSS Production Routing Approval",
	"CSS Quality Batch Disposition",
	"CSS Quality Specification",
	"CSS Substitution Approval",
)


def _scope_matches(row, company, unit):
	return (not row.get("company") or row.company == company) and (
		not row.get("css_organizational_unit") or row.css_organizational_unit == unit
	)


def _scope_specificity(row):
	return int(bool(row.get("company"))) + 2 * int(bool(row.get("css_organizational_unit")))


def select_effective_rule(candidates, reference_doctype, company, unit, on_date):
	matches = [
		row
		for row in candidates
		if row.reference_doctype == reference_doctype
		and _scope_matches(row, company, unit)
		and getdate(row.valid_from) <= getdate(on_date) <= getdate(row.valid_to)
	]
	if not matches:
		return None
	matches.sort(
		key=lambda row: (
			_scope_specificity(row),
			getdate(row.valid_from).toordinal(),
			row.name,
		),
		reverse=True,
	)
	best = matches[0]
	best_key = (_scope_specificity(best), getdate(best.valid_from).toordinal())
	if sum(
		(_scope_specificity(row), getdate(row.valid_from).toordinal()) == best_key
		for row in matches
	) > 1:
		raise ValueError("More than one effective approval rule matches this document.")
	return best


def select_effective_delegation(candidates, delegator, role, company, unit, on_date):
	matches = [
		row
		for row in candidates
		if row.delegator == delegator
		and row.approval_role == role
		and _scope_matches(row, company, unit)
		and getdate(row.valid_from) <= getdate(on_date) <= getdate(row.valid_to)
	]
	if not matches:
		return None
	matches.sort(
		key=lambda row: (
			_scope_specificity(row),
			getdate(row.valid_from).toordinal(),
			row.name,
		),
		reverse=True,
	)
	best = matches[0]
	best_key = (_scope_specificity(best), getdate(best.valid_from).toordinal())
	if sum(
		(_scope_specificity(row), getdate(row.valid_from).toordinal()) == best_key
		for row in matches
	) > 1:
		raise ValueError("More than one active approval delegation matches this approver.")
	return best


def get_active_approval_rule(reference_doctype, company, unit, on_date=None):
	if reference_doctype not in APPROVAL_DOCTYPES:
		return None
	candidates = frappe.get_all(
		"CSS Approval Workflow Rule",
		filters={"reference_doctype": reference_doctype, "docstatus": 1},
		fields=[
			"name",
			"reference_doctype",
			"company",
			"css_organizational_unit",
			"approval_role",
			"escalation_role",
			"escalation_after_hours",
			"valid_from",
			"valid_to",
		],
		ignore_permissions=True,
	)
	try:
		return select_effective_rule(candidates, reference_doctype, company, unit, on_date or nowdate())
	except ValueError as error:
		frappe.throw(_(str(error)))


def get_active_delegation(delegator, role, company, unit, on_date=None):
	candidates = frappe.get_all(
		"CSS Approval Delegation",
		filters={
			"delegator": delegator,
			"approval_role": role,
			"docstatus": 1,
		},
		fields=[
			"name",
			"delegator",
			"delegate",
			"approval_role",
			"company",
			"css_organizational_unit",
			"valid_from",
			"valid_to",
		],
		ignore_permissions=True,
	)
	try:
		return select_effective_delegation(candidates, delegator, role, company, unit, on_date or nowdate())
	except ValueError as error:
		frappe.throw(_(str(error)))


def _has_role_and_scope(user, role, company, unit):
	if user in (None, "", "Guest") or not frappe.db.get_value("User", user, "enabled"):
		return False
	if role not in frappe.get_roles(user):
		return False
	if is_system_manager(user):
		return True
	if unit:
		return unit in get_accessible_unit_names(user)
	if company:
		return frappe.has_permission("Company", "read", doc=company, user=user)
	return True


def _eligible_users(role, company, unit, reference_doctype=None):
	users = frappe.get_all(
		"Has Role",
		filters={"role": role},
		pluck="parent",
		ignore_permissions=True,
	)
	return sorted(
		{
			user
			for user in users
			if _has_role_and_scope(user, role, company, unit)
			and (
				not reference_doctype
				or frappe.has_permission(reference_doctype, "submit", user=user)
			)
		}
	)


def _get_source(doctype, name):
	if doctype not in APPROVAL_DOCTYPES:
		frappe.throw(_("This document type is not supported by CSS approval workflows."))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Only draft documents can be submitted for approval."))
	return doc


def _source_scope(doc):
	company = doc.get("company")
	unit = doc.get("css_organizational_unit")
	if unit and not company:
		company = frappe.db.get_value("CSS Organizational Unit", unit, "company")
	return company, unit


def _latest_request(doctype, name):
	return frappe.get_all(
		"CSS Approval Request",
		filters={"reference_doctype": doctype, "reference_name": name},
		fields=["name", "status", "requester", "source_modified"],
		order_by="creation desc",
		limit=1,
		ignore_permissions=True,
	)


@frappe.whitelist()
def get_approval_options(doctype, name):
	doc = _get_source(doctype, name)
	company, unit = _source_scope(doc)
	rule = get_active_approval_rule(doctype, company, unit)
	if not rule:
		return {"rule": None}

	latest = _latest_request(doctype, name)
	return {
		"rule": rule.name,
		"approval_role": rule.approval_role,
		"approvers": _eligible_users(rule.approval_role, company, unit, doctype),
		"escalation_role": rule.escalation_role,
		"escalation_approvers": (
			_eligible_users(rule.escalation_role, company, unit, doctype)
			if rule.escalation_role
			else []
		),
		"escalation_after_hours": rule.escalation_after_hours,
		"existing_request": latest[0].name if latest else None,
		"existing_status": latest[0].status if latest else None,
	}


def _create_todo(request_name, assigned_to, description):
	existing = frappe.db.exists(
		"ToDo",
		{
			"reference_type": "CSS Approval Request",
			"reference_name": request_name,
			"allocated_to": assigned_to,
			"status": "Open",
		},
	)
	if existing:
		return existing
	todo = frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": assigned_to,
			"reference_type": "CSS Approval Request",
			"reference_name": request_name,
			"description": description,
			"status": "Open",
		}
	)
	todo.insert(ignore_permissions=True)
	return todo.name


@frappe.whitelist()
def request_css_approval(doctype, name, approver, escalation_approver=None):
	source = _get_source(doctype, name)
	company, unit = _source_scope(source)
	rule = get_active_approval_rule(doctype, company, unit)
	if not rule:
		frappe.throw(_("No active CSS Approval Workflow Rule applies to this document."))
	if source.owner == approver or frappe.session.user == approver:
		frappe.throw(_("The requester or document owner cannot be the assigned approver."))
	if approver not in _eligible_users(rule.approval_role, company, unit, doctype):
		frappe.throw(_("The selected approver does not hold the required role or organizational scope."))
	if rule.escalation_after_hours:
		if not escalation_approver:
			frappe.throw(_("Select an authorized escalation approver for this workflow."))
		if escalation_approver in (frappe.session.user, approver, source.owner):
			frappe.throw(_("The escalation approver must differ from the requester and primary approver."))
		if escalation_approver not in _eligible_users(
			rule.escalation_role, company, unit, doctype
		):
			frappe.throw(_("The selected escalation approver does not hold the required role or scope."))
	elif escalation_approver:
		frappe.throw(_("This workflow has no escalation step; do not select an escalation approver."))

	latest = _latest_request(doctype, name)
	if latest and latest[0].status in ("Pending", "Escalated"):
		frappe.throw(_("This document already has an approval request in progress."))

	now = now_datetime()
	delegation = get_active_delegation(approver, rule.approval_role, company, unit, nowdate())
	current_approver = delegation.delegate if delegation else approver
	if current_approver in (frappe.session.user, source.owner):
		frappe.throw(_("The effective approver cannot be the requester or document owner."))
	if not _has_role_and_scope(
		current_approver, rule.approval_role, company, unit
	) or not frappe.has_permission(doctype, "submit", user=current_approver):
		frappe.throw(_("The effective approver is not eligible to submit this document."))
	request = frappe.get_doc(
		{
			"doctype": "CSS Approval Request",
			"reference_doctype": doctype,
			"reference_name": name,
			"workflow_rule": rule.name,
			"company": company,
			"css_organizational_unit": unit,
			"requester": frappe.session.user,
			"source_owner": source.owner,
			"source_modified": str(source.modified or ""),
			"approval_role": rule.approval_role,
			"current_approval_role": rule.approval_role,
			"primary_approver": approver,
			"current_principal": approver,
			"current_approver": current_approver,
			"delegation": delegation.name if delegation else None,
			"escalation_role": rule.escalation_role,
			"escalation_approver": escalation_approver,
			"requested_on": now,
			"due_on": (
				add_to_date(now, hours=int(rule.escalation_after_hours), as_datetime=True)
				if rule.escalation_after_hours
				else None
			),
			"status": "Pending",
		}
	)
	request.flags.from_approval_service = True
	request.insert(ignore_permissions=True)
	_create_todo(
		request.name,
		current_approver,
		_("Approval requested for {0} {1}.").format(doctype, name),
	)
	return request.name


def _can_decide(request, user):
	if user == "Administrator":
		return True
	role = request.current_approval_role
	principal = request.current_principal
	if not _has_role_and_scope(user, role, request.company, request.css_organizational_unit):
		return False
	if not frappe.has_permission(request.reference_doctype, "submit", user=user):
		return False
	if user == principal or user == request.current_approver:
		if user == request.current_approver and request.delegation and user != principal:
			delegation = frappe.get_doc("CSS Approval Delegation", request.delegation)
			if delegation.docstatus != 1 or not (
				getdate(delegation.valid_from) <= getdate(nowdate()) <= getdate(delegation.valid_to)
			):
				return False
			if delegation.delegate != user or delegation.delegator != principal:
				return False
		return True
	delegation = get_active_delegation(
		principal, role, request.company, request.css_organizational_unit, nowdate()
	)
	return bool(delegation and delegation.delegate == user)


@frappe.whitelist()
def get_approval_request_actions(request_name):
	request = frappe.get_doc("CSS Approval Request", request_name)
	request.check_permission("read")
	return {
		"can_decide": request.status in ("Pending", "Escalated")
		and _can_decide(request, frappe.session.user),
		"reference_doctype": request.reference_doctype,
		"reference_name": request.reference_name,
	}


def _close_request_todos(request_name):
	todo_names = frappe.get_all(
		"ToDo",
		filters={
			"reference_type": "CSS Approval Request",
			"reference_name": request_name,
			"status": "Open",
		},
		pluck="name",
		ignore_permissions=True,
	)
	for name in todo_names:
		frappe.db.set_value("ToDo", name, "status", "Closed", update_modified=False)


@frappe.whitelist()
def decide_css_approval_request(request_name, decision, decision_note):
	if decision not in ("Approve", "Reject"):
		frappe.throw(_("Choose Approve or Reject."))
	if not (decision_note or "").strip():
		frappe.throw(_("Record the approval or rejection reason."))

	request = frappe.get_doc("CSS Approval Request", request_name)
	request.check_permission("read")
	if request.status not in ("Pending", "Escalated"):
		frappe.throw(_("This approval request is no longer pending."))
	actor = frappe.session.user
	if actor != "Administrator" and not _can_decide(request, actor):
		frappe.throw(_("You are not the current authorized approver for this request."))
	if actor != "Administrator" and (
		actor in (request.requester, request.source_owner)
	):
		frappe.throw(_("The requester and document owner cannot approve their own submission."))

	source = frappe.get_doc(request.reference_doctype, request.reference_name)
	source.check_permission("submit")
	if source.docstatus != 0:
		frappe.throw(_("Only a draft source document can be approved."))
	if str(source.modified or "") != request.source_modified:
		frappe.throw(
			_("The source document changed after approval was requested. Request approval again.")
		)

	request.decision_by = actor
	request.decision_on = now_datetime()
	request.decision_note = decision_note.strip()
	request.status = "Approved" if decision == "Approve" else "Rejected"
	if actor not in (request.current_principal, request.current_approver):
		request.delegated_from = request.current_principal
	request.flags.from_approval_service = True
	request.save(ignore_permissions=True)

	if decision == "Reject":
		_close_request_todos(request.name)
		return {"status": request.status, "reference_doctype": source.doctype, "reference_name": source.name}

	if source.meta.has_field("approved_by"):
		source.approved_by = actor
	if source.meta.has_field("approved_on"):
		source.approved_on = request.decision_on
	if source.meta.has_field("css_approval_request"):
		source.css_approval_request = request.name
	source.submit()
	if source.docstatus != 1:
		frappe.throw(_("The source document was not submitted by the approval action."))
	_close_request_todos(request.name)
	return {"status": request.status, "reference_doctype": source.doctype, "reference_name": source.name}


def enforce_approval_request(doc, method=None):
	if doc.doctype not in APPROVAL_DOCTYPES:
		return
	company, unit = _source_scope(doc)
	rule = get_active_approval_rule(doc.doctype, company, unit)
	latest = _latest_request(doc.doctype, doc.name)
	request = frappe.get_doc("CSS Approval Request", latest[0].name) if latest else None
	if not request:
		if rule:
			frappe.throw(_("Request approval through the CSS Approval Request workflow before submitting."))
		return
	if request.status in ("Pending", "Escalated"):
		frappe.throw(_("This document has a pending approval request; the assigned approver must act on it."))
	if request.status == "Rejected":
		frappe.throw(_("This document was rejected; update it and submit a new approval request."))
	if request.status != "Approved" or request.decision_by != frappe.session.user:
		frappe.throw(_("Submit this document only through its recorded approval decision."))
	persisted_modified = frappe.db.get_value(doc.doctype, doc.name, "modified")
	if request.source_modified != str(persisted_modified or ""):
		frappe.throw(_("The document changed after approval; obtain a new approval decision."))
	if frappe.session.user != "Administrator" and frappe.session.user in (
		request.requester,
		request.source_owner,
	):
		frappe.throw(_("The requester and document owner cannot submit an approved document."))
	if doc.meta.has_field("approved_by"):
		doc.approved_by = request.decision_by
	if doc.meta.has_field("approved_on"):
		doc.approved_on = request.decision_on
	if doc.meta.has_field("css_approval_request"):
		doc.css_approval_request = request.name


def approval_request_query(user=None):
	user = user or frappe.session.user
	if is_system_manager(user) or "CSS Core Manager" in frappe.get_roles(user):
		return None
	escaped = frappe.db.escape(user)
	fields = (
		"requester",
		"source_owner",
		"primary_approver",
		"current_principal",
		"current_approver",
		"escalation_approver",
		"decision_by",
	)
	return "(" + " or ".join(
		f"`tabCSS Approval Request`.`{field}` = {escaped}" for field in fields
	) + ")"


def approval_request_has_permission(doc, user=None, ptype=None):
	user = user or frappe.session.user
	if ptype != "read":
		return False
	if is_system_manager(user) or "CSS Core Manager" in frappe.get_roles(user):
		return True
	if doc.get("css_organizational_unit") and (
		doc.css_organizational_unit not in get_accessible_unit_names(user)
	):
		return False
	if doc.get("company") and not doc.get("css_organizational_unit") and not frappe.has_permission(
		"Company", "read", doc=doc.company, user=user
	):
		return False
	return user in {
		doc.get("requester"),
		doc.get("source_owner"),
		doc.get("primary_approver"),
		doc.get("current_principal"),
		doc.get("current_approver"),
		doc.get("escalation_approver"),
		doc.get("decision_by"),
	}


def escalate_due_approvals():
	now = now_datetime()
	requests = frappe.get_all(
		"CSS Approval Request",
		filters={"status": "Pending", "due_on": ["<=", now]},
		fields=[
			"name",
			"company",
			"css_organizational_unit",
			"approval_role",
			"reference_doctype",
			"escalation_role",
			"escalation_approver",
			"current_approver",
		],
		ignore_permissions=True,
	)
	for row in requests:
		if not row.escalation_role or not row.escalation_approver:
			continue
		if not _has_role_and_scope(
			row.escalation_approver,
			row.escalation_role,
			row.company,
			row.css_organizational_unit,
		) or not frappe.has_permission(
			row.reference_doctype, "submit", user=row.escalation_approver
		):
			frappe.logger("css_group_core.approvals").warning(
				"Approval request %s is due but its configured escalation user is no longer eligible.",
				row.name,
			)
			continue
		request = frappe.get_doc("CSS Approval Request", row.name)
		delegation = get_active_delegation(
			row.escalation_approver,
			row.escalation_role,
			row.company,
			row.css_organizational_unit,
			now.date(),
		)
		current_approver = delegation.delegate if delegation else row.escalation_approver
		if current_approver in (request.requester, request.source_owner):
			frappe.logger("css_group_core.approvals").warning(
				"Approval request %s cannot escalate to its requester or source owner.",
				request.name,
			)
			continue
		if not _has_role_and_scope(
			current_approver,
			row.escalation_role,
			row.company,
			row.css_organizational_unit,
		) or not frappe.has_permission(
			row.reference_doctype, "submit", user=current_approver
		):
			continue
		_close_assignee_todo(request.name, row.current_approver)
		request.status = "Escalated"
		request.current_principal = row.escalation_approver
		request.current_approver = current_approver
		request.current_approval_role = row.escalation_role
		request.delegation = delegation.name if delegation else None
		request.escalated_on = now
		request.flags.from_approval_service = True
		request.save(ignore_permissions=True)
		_create_todo(
			request.name,
			current_approver,
			_("Escalated approval request {0} requires your decision.").format(request.name),
		)


def _close_assignee_todo(request_name, user):
	todo_names = frappe.get_all(
		"ToDo",
		filters={
			"reference_type": "CSS Approval Request",
			"reference_name": request_name,
			"allocated_to": user,
			"status": "Open",
		},
		pluck="name",
		ignore_permissions=True,
	)
	for name in todo_names:
		frappe.db.set_value("ToDo", name, "status", "Closed", update_modified=False)
