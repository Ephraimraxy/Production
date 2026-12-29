"""What the help assistant can understand and look up: forgiving of typing mistakes, and honest live figures.

Everything here only reads, and only what the person is allowed to see. Jobs that change anything are in assistant.py
and always need a Confirm click.
"""

import difflib
import re

import frappe
from frappe import _
from frappe.utils import add_days, add_months, get_first_day, get_last_day, getdate, nowdate

from css_group_core import help_center

# Words the assistant understands that may not appear in the guide text itself.
DOMAIN_WORDS = (
	"attendance downtime approval approvals policy company accounts accounting readiness pending overdue efficiency tolerance "
	"maintenance production practice starter everything defaults connection pull test show open switch change figures "
	"dashboard runs output loss waste unexplained flagged inventory stock warehouse supplier customer password user users "
	"report reports history rates limits quality safety phone offline machine shift shifts plan plans reconciliation tour "
	"guide help rms fingerprint token delegation escalation reason reasons administrator manager ready complete finished done waiting"
).split()

SYNONYMS = {
	"staff": "user", "staffs": "user", "employee": "user", "employees": "user", "worker": "user", "workers": "user",
	"stoppage": "downtime", "stoppages": "downtime", "breakdown": "downtime", "breakdowns": "downtime",
	"wastage": "waste", "shrinkage": "loss", "losses": "loss", "efficiency": "oee",
	"produced": "output", "production figures": "output", "batch": "run", "batches": "runs",
	"authorise": "approve", "authorize": "approve", "sign": "approve",
}

KPI_WORDS = {
	"runs": r"\bruns?\b|\bshifts? run",
	"average_oee": r"\boee\b|efficien|performance",
	"good_output": r"\boutput\b|good output|how much (was )?(made|produced)",
	"downtime_hours": r"downtime|stoppage|breakdown|hours lost",
	"flagged_runs": r"flag|integrity",
	"unexplained_loss_percent": r"\bloss\b|\bwaste\b|unexplained|shrink",
	"over_tolerance": r"tolerance",
	"overdue_maintenance": r"maintenance|overdue",
}


# ---------------------------------------------------------------- typing mistakes
def _vocabulary(mode):
	words = set(DOMAIN_WORDS)
	for topic in help_center.topics_for(mode):
		for text in (topic["title"], " ".join(topic.get("keywords", [])), topic["summary"]):
			words |= set(re.findall(r"[a-z]{4,}", (text or "").lower()))
	return words


def correct_text(text, mode="user"):
	"""Fix small spelling mistakes ('attendence', 'aproval') and swap everyday words for the ones the guide uses."""
	vocab = _vocabulary(mode)
	out = []
	for token in re.findall(r"[A-Za-z0-9']+|[^\sA-Za-z0-9']", (text or "")):
		low = token.lower()
		if low in SYNONYMS:
			out.append(SYNONYMS[low])
		elif len(low) >= 4 and low.isalpha() and low not in vocab:
			close = difflib.get_close_matches(low, vocab, n=1, cutoff=0.8)
			out.append(close[0] if close else token)
		else:
			out.append(token)
	return " ".join(out)


def did_you_mean(text, mode, limit=3):
	"""Topic titles closest to a question nothing matched, so the person can tap instead of retyping."""
	topics = help_center.topics_for(mode)
	titles = {t["title"]: t for t in topics}
	words = set(re.findall(r"[a-z]{4,}", (text or "").lower()))
	scored = []
	for title, topic in titles.items():
		pool = set(re.findall(r"[a-z]{4,}", (title + " " + " ".join(topic.get("keywords", []))).lower()))
		best = sum(max([difflib.SequenceMatcher(None, w, p).ratio() for p in pool] or [0]) for w in words) if words else 0
		scored.append((best, title))
	scored.sort(reverse=True)
	return [t for s, t in scored[:limit] if s > 0.6]


# ---------------------------------------------------------------- periods and company
def parse_period(text):
	"""(from, to, label) from words such as today, this week, last month, last 14 days. Default: last 30 days."""
	text = (text or "").lower()
	today = getdate(nowdate())
	if "yesterday" in text:
		d = add_days(today, -1)
		return d, d, _("yesterday")
	if "today" in text:
		return today, today, _("today")
	m = re.search(r"last (\d{1,3}) days?", text)
	if m:
		n = min(max(int(m.group(1)), 1), 400)
		return add_days(today, -(n - 1)), today, _("the last {0} days").format(n)
	if "this week" in text:
		start = add_days(today, -today.weekday())
		return start, today, _("this week")
	if "last week" in text:
		start = add_days(today, -today.weekday() - 7)
		return start, add_days(start, 6), _("last week")
	if "this month" in text:
		return get_first_day(today), today, _("this month")
	if "last month" in text:
		first = get_first_day(add_months(today, -1))
		return first, get_last_day(first), _("last month")
	if "this year" in text:
		return getdate(f"{today.year}-01-01"), today, _("this year")
	return add_days(today, -29), today, _("the last 30 days")


def default_company():
	company = frappe.defaults.get_global_default("company")
	if company and frappe.db.exists("Company", company):
		return company
	from css_group_core.accounts_setup import COMPANY

	if frappe.db.exists("Company", COMPANY):
		return COMPANY
	return frappe.db.get_value("Company", {}, "name")


# ---------------------------------------------------------------- live figures (read only)
def figures(text):
	"""Answer 'how is our OEE this month' from the same numbers as the Management Dashboard."""
	from css_group_core import kpi_definitions, management_dashboard

	company = default_company()
	if not company:
		return {"reply": _("There is no company set up yet, so there are no figures to show."), "buttons": [], "pending": []}
	start, end, label = parse_period(text)
	data = management_dashboard.get_dashboard(company, str(start), str(end))
	defs = kpi_definitions.get_definitions()
	keys = [k for k, pattern in KPI_WORDS.items() if re.search(pattern, text.lower())]
	if not keys:
		keys = [t["key"] for t in data["tiles"]]
	lines = []
	for key in keys:
		d = defs.get(key)
		if not d or key not in data["headline"]:
			continue
		value = data["headline"][key]
		shown = _("no data yet") if value is None else f"{value:g}"
		status = kpi_definitions.target_status(value, d["target_value"], d["lower_is_better"])
		note = ""
		if d["target_value"] is not None and status:
			note = _(" (target {0}: {1})").format(f"{d['target_value']:g}", _("met") if status == "met" else _("missed"))
		unit = "" if value is None else d["unit"]
		lines.append(f"{d['label']}: {shown} {unit}{note}".replace("  ", " ").replace(" (", " (").strip())
	if not data["headline"].get("runs"):
		lines.append(_("There are no submitted production runs in this period, so these figures are empty. Practice runs stay in Draft until submitted."))
	reply = _("For {0} ({1} to {2}):").format(label, start, end) + "\n" + "\n".join(lines)
	return {"reply": reply, "buttons": [{"label": _("Open the Management Dashboard"), "route": "/app/css-management"}], "pending": []}


def pending_approvals():
	"""Approvals waiting for this person (an administrator sees everyone's)."""
	if not frappe.has_permission("CSS Approval Request", "read"):
		return {"reply": _("You do not have access to approval requests."), "buttons": [], "pending": []}
	admin = help_center.get_mode() == "admin"
	filters = {"status": ["in", ["Pending", "Escalated"]]}
	rows = frappe.get_list("CSS Approval Request", filters=filters, fields=["name", "reference_doctype", "reference_name", "due_on", "status", "current_approver"],
		order_by="due_on asc", limit=50)
	if not admin:
		rows = [r for r in rows if r.current_approver == frappe.session.user]
	if not rows:
		return {"reply": _("Nothing is waiting for approval{0}.").format("" if admin else _(" from you")), "buttons": [], "pending": []}
	late = [r for r in rows if r.due_on and getdate(r.due_on) < getdate(nowdate())]
	lines = [f"{r.reference_doctype} {r.reference_name}" + (_(" (overdue)") if r in late else "") for r in rows[:5]]
	reply = _("{0} waiting{1}, {2} overdue:").format(len(rows), "" if admin else _(" for you"), len(late)) + "\n" + "\n".join(lines)
	return {"reply": reply, "buttons": [{"label": _("Open approval requests"), "route": "/app/css-approval-request"}], "pending": []}


def recent_runs(text):
	if not frappe.has_permission("CSS Manufacturing Run", "read"):
		return {"reply": _("You do not have access to production runs."), "buttons": [], "pending": []}
	start, end, label = parse_period(text)
	filters = {"shift_date": ["between", [start, end]]}
	if re.search(r"flag|integrity|problem|issue", text.lower()):
		filters["integrity_flag_count"] = [">", 0]
	rows = frappe.get_list("CSS Manufacturing Run", filters=filters, fields=["name", "run_code", "shift_date", "workstation", "oee_percent", "integrity_flag_count", "docstatus"],
		order_by="shift_date desc", limit=6)
	if not rows:
		return {"reply": _("No runs found for {0}.").format(label), "buttons": [], "pending": []}
	lines = [f"{r.run_code or r.name}, {r.shift_date}, {r.workstation or '-'}: OEE {r.oee_percent or 0:g}%"
		+ (_(", {0} integrity flags").format(r.integrity_flag_count) if r.integrity_flag_count else "")
		+ (_(" (draft)") if r.docstatus == 0 else "") for r in rows]
	return {"reply": _("Latest runs for {0}:").format(label) + "\n" + "\n".join(lines),
		"buttons": [{"label": _("Open all runs"), "route": "/app/css-manufacturing-run"}], "pending": []}


def readiness_summary():
	from css_group_core import accounts_setup

	accounts_setup.require_manager()
	company = default_company()
	rows = accounts_setup.readiness(company or accounts_setup.COMPANY)
	open_rows = [r for r in rows if r["status"] in (_("Needs CSS"), _("Needs accountant"))]
	lines = [f"{r['check']}: {r['status']}" for r in open_rows[:6]]
	reply = _("{0} of {1} accounts and inventory items still need someone:").format(len(open_rows), len(rows)) + "\n" + "\n".join(lines)
	return {"reply": reply, "buttons": [{"label": _("Open the readiness checklist"), "route": "/app/query-report/CSS%20Readiness%20Checklist"}], "pending": []}


def explain_setting(text, mode):
	"""What the approval policy or a KPI target is right now."""
	from css_group_core import kpi_definitions

	low = text.lower()
	if re.search(r"policy|approval rule|who approves", low) and frappe.db.exists("DocType", "CSS Policy Settings"):
		rows = frappe.get_doc("CSS Policy Settings").rows
		active = frappe.db.count("CSS Approval Workflow Rule", {"docstatus": 1})
		lines = [f"{r.reference_doctype}: {r.approval_role or '-'}" + ("" if r.is_enabled else _(" (off)")) for r in rows]
		reply = _("The proposed approval policy has {0} rows; {1} approval rules are switched on now.").format(len(rows), active) + "\n" + "\n".join(lines)
		return {"reply": reply, "buttons": [{"label": _("Open Approval Policy"), "route": "/app/css-policy-settings"}], "pending": []}
	defs = kpi_definitions.get_definitions()
	lines = [f"{d['label']}: target {d['target_value'] if d['target_value'] is not None else 'none'} {d['unit']}" for d in defs.values() if d["enabled"]]
	return {"reply": _("Dashboard targets right now:") + "\n" + "\n".join(lines),
		"buttons": [{"label": _("Edit KPI definitions"), "route": "/app/css-kpi-definition"}] if mode == "admin" else [], "pending": []}
