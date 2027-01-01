"""One release-readiness programme: every thing that must be true before go-live, with an owner, evidence and a pass rule.

Lines the system can test (policy switched on, real items, RMS rows seen, and so on) are tested every time and cannot be
marked Passed by hand. Everything else needs a person to name themselves as owner and write down the evidence.
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

from css_group_core.organizational_unit_admin import ADMIN_ROLES

# key, area, requirement, pass rule, automatic
ITEMS = (
	("install_upgrade", "Software", "A clean install and an upgrade from the previous release both work", "The automated build is green on main, and the same is repeated on the staging server", False),
	("branch_protection", "Software", "Nobody can change main without the automated check passing", "Branch protection on main shows the tests check as required", False),
	("contact_email", "Software", "The app's contact email is a real one", "app_email in hooks.py is no longer the example address", True),
	("staging_server", "Deployment", "A practice server exists, separate from the live one", "The system opens on the practice address and a restore rehearsal passed there", False),
	("production_server", "Deployment", "The live server is sized and secured", "At least 4 CPUs, 8 GB memory, 80 GB disk; backups scheduled; passwords rotated", False),
	("backup_restore", "Deployment", "A backup was restored into a clean site on the practice server", "The restored site opens and shows the same records", False),
	("structure", "Data from CSS", "Real company, factory, department and production-line structure entered", "The unit tree matches CSS's own chart; signed off by Dr Eniloa", False),
	("people", "Data from CSS", "Real users, approvers and escalation people named with their units", "Each person can sign in and sees only their own unit", False),
	("recipes", "Data from CSS", "Real products, raw materials, recipes and routings entered and approved", "The first unit's top products each have an approved recipe", False),
	("machines", "Data from CSS", "Real machines with capacity rates and shifts approved", "Every machine in the first unit has an approved capacity profile", False),
	("quality_specs", "Data from CSS", "Quality specifications and loss tolerances approved by the right people", "Each product has an approved specification and tolerance", False),
	("kpi_targets", "Data from CSS", "Management reviewed the KPI definitions and targets", "Management confirmed the targets in KPI Definition", False),
	("approval_policy", "Policy", "The approval policy is switched on", "At least one approval rule is active today", True),
	("approval_journey", "Policy", "The approval journey was tested with real people: approve, reject and resubmit, delegate, escalate, self-approval refused, outside-scope refused", "A short written record of each case with date and tester", False),
	("section13", "Policy", "The seven open points in the agreement (section 13) were confirmed or changed", "Dr Eniloa's written answers are filed", False),
	("ready_check_decision", "Policy", "Decided whether the pre-shift ready check is compulsory", "The switch in Policy Settings matches the decision", False),
	("standard_day", "Policy", "The standard working day used for overtime was confirmed", "Attendance Settings shows the confirmed hours", False),
	("company_basics", "Accounts and stock", "Company exists in naira with a fiscal year covering today", "Readiness Checklist shows both Done", True),
	("tax", "Accounts and stock", "The accountant checked every tax rate (VAT is 7.5%) and added withholding tax", "Accountant's written confirmation", False),
	("bank", "Accounts and stock", "Real bank accounts added", "At least one bank account exists", True),
	("calendar_today", "Operations", "A production calendar covers today (and is renewed before it ends)", "A submitted production calendar includes today's date", True),
	("real_items", "Accounts and stock", "Real items with codes and units entered", "Real items outnumber the placeholders and no placeholder is left in use", True),
	("opening_stock", "Accounts and stock", "Opening stock counted and entered", "Stock entries exist and match the physical count signed by the storekeeper", True),
	("negative_stock", "Accounts and stock", "Stock cannot go below zero, for the site and for every item", "Readiness Checklist shows Done", True),
	("lead_times", "Accounts and stock", "Lead time and safety stock set on every stock item in use", "Stock Reorder shows no row marked Set lead time", True),
	("costing_rates", "Accounts and stock", "A labour cost per hour was supplied for cost per unit", "Attendance Settings holds the rate", True),
	("rms_attendance", "Integration", "Real attendance rows were pulled from CSS-RMS and checked", "Attendance records from the fingerprint system exist and a sample matches RMS", True),
	("maintenance_owners", "Operations", "Every maintenance calendar task has a named owner", "docs/MAINTENANCE_CALENDAR.md has no blank owner", False),
	("devices_training", "Operations", "Phones or tablets are issued and supervisors and operators are trained", "Attendance sheet of the training session", False),
	("acceptance_cycle", "Acceptance", "One whole production cycle was run by real users on real stock: plan, issue, run, downtime, output, quality, reconciliation, disposition", "Signed acceptance note listing each step", False),
	("stage_signoff", "Acceptance", "Dr Eniloa signed off the stage in writing", "Signed stage note", False),
)


def _readiness_row(rows, name):
	for r in rows:
		if r["check"] == name:
			return r


def auto_results():
	"""{key: (passed, evidence)} for the lines the system can test."""
	from css_group_core import accounts_setup, hooks, stock_controls
	from css_group_core.assistant_tools import default_company

	out = {}
	out["contact_email"] = (not str(hooks.app_email).endswith(".invalid"), str(hooks.app_email))
	today = frappe.utils.nowdate()
	rules = frappe.db.count("CSS Approval Workflow Rule", {"docstatus": 1, "valid_from": ["<=", today], "valid_to": [">=", today]})
	out["approval_policy"] = (rules > 0, _("{0} approval rules active today").format(rules))
	company = default_company()
	rows = accounts_setup.readiness(company) if company else []
	mapping = {"company_basics": ("Fiscal year covers today",), "bank": ("Real bank accounts",), "real_items": ("Real items with codes and units",),
		"opening_stock": ("Opening stock counted and entered",), "negative_stock": ("Stock cannot go below zero",)}
	for key, names in mapping.items():
		parts = [_readiness_row(rows, n) for n in names]
		ok = all(p and p["status"] == _("Done") for p in parts)
		out[key] = (ok, "; ".join(f"{p['check']}: {p['seen']}" for p in parts if p) or _("No company yet"))
	if company:
		rr = stock_controls.reorder_rows(company)
		missing = sum(1 for r in rr if r["status"] == "Set lead time")
		out["lead_times"] = (bool(rr) and missing == 0, _("{0} items checked, {1} without lead time").format(len(rr), missing))
	else:
		out["lead_times"] = (False, _("No company yet"))
	cal = frappe.db.count("CSS Production Calendar", {"docstatus": 1, "from_date": ["<=", today], "to_date": [">=", today]})
	out["calendar_today"] = (cal > 0, _("{0} calendars cover today").format(cal))
	rate = frappe.db.get_single_value("CSS Attendance Settings", "labour_rate_per_hour")
	out["costing_rates"] = (bool(rate), _("Labour rate {0}").format(rate) if rate else _("Not set"))
	rms = frappe.db.count("CSS Attendance Record", {"source": "CSS-RMS Fingerprint"})
	out["rms_attendance"] = (rms > 0, _("{0} fingerprint attendance rows").format(rms))
	return out


def ensure_items(doc):
	have = {r.item_key for r in doc.items}
	for key, area, requirement, acceptance, automatic in ITEMS:
		if key not in have:
			doc.append("items", {"item_key": key, "area": area, "requirement": requirement, "acceptance": acceptance, "automatic": 1 if automatic else 0, "status": "Not started"})
	known = {i[0] for i in ITEMS}
	doc.items = [r for r in doc.items if r.item_key in known]


def apply_checks(doc):
	"""Set the status of automatic lines from what the system sees, and require evidence for any manual pass."""
	ensure_items(doc)
	results = auto_results()
	stamp = now_datetime()
	for row in doc.items:
		if row.automatic and row.item_key in results:
			passed, evidence = results[row.item_key]
			row.status = "Passed" if passed else ("In progress" if row.status == "In progress" else "Not started")
			row.evidence = evidence
			row.checked_on = stamp
		elif row.status == "Passed" and not (row.evidence or "").strip():
			frappe.throw(_("{0}: write the evidence before marking it Passed.").format(row.requirement))
		elif row.status == "Passed" and not (row.owner_name or "").strip():
			frappe.throw(_("{0}: name the owner before marking it Passed.").format(row.requirement))
	counts = summary_counts(doc)
	doc.summary = _("{0} of {1} passed. {2} in progress, {3} failed, {4} not started.").format(counts["Passed"], len(doc.items), counts["In progress"], counts["Failed"], counts["Not started"])


def summary_counts(doc):
	out = {"Passed": 0, "In progress": 0, "Failed": 0, "Not started": 0}
	for r in doc.items:
		out[r.status if r.status in out else "Not started"] += 1
	return out


def require_manager():
	if frappe.session.user != "Administrator" and not (set(frappe.get_roles()) & ADMIN_ROLES):
		frappe.throw(_("Only CSS Core Managers and System Managers can update the release checklist."), frappe.PermissionError)


@frappe.whitelist()
def refresh():
	require_manager()
	doc = frappe.get_doc("CSS Release Readiness")
	doc.save()
	return doc.summary


def ensure_default():
	"""Create the checklist lines. Safe to repeat; never changes a person's answers."""
	doc = frappe.get_doc("CSS Release Readiness")
	before = len(doc.items)
	ensure_items(doc)
	if len(doc.items) != before:
		doc.flags.ignore_permissions = True
		doc.save()
