"""History of the rules and operating settings: machine rates, loss tolerances, quality specifications, production calendars and recipes
(approved by submitting, changed by cancelling and amending), and the masters that are edited in place: shifts, downtime reasons, KPI
definitions, items, machines, warehouses and units of measure.

Each submit, cancel or real change adds an immutable line with a fingerprint, so the figures that applied on any past date can be shown.
Records that existed before history began get one Baseline line, dated when they were last modified. An edit that changes no recorded
figure adds nothing.
"""

import hashlib
import json

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, getdate, now_datetime

from css_group_core.organizational_unit_admin import ADMIN_ROLES

KINDS = {
	"CSS Machine Capacity Profile": _("Machine rate"),
	"CSS Loss Tolerance": _("Loss tolerance"),
	"CSS Quality Specification": _("Quality specification"),
	"CSS Production Calendar": _("Production calendar"),
	"BOM": _("Recipe (BOM)"),
}
MASTERS = {
	"CSS Production Shift Pattern": _("Shift"),
	"CSS Downtime Reason": _("Downtime reason"),
	"CSS KPI Definition": _("KPI definition"),
	"Item": _("Item"),
	"Workstation": _("Machine"),
	"Warehouse": _("Warehouse"),
	"UOM": _("Unit of measure"),
}
LABELS = {**KINDS, **MASTERS}
FIELDS = ("company", "item_code", "workstation", "css_organizational_unit", "valid_from", "valid_to")


def figures_for(doc):
	"""A short plain-words summary of the numbers that matter for this kind of record."""
	g = doc.get
	if doc.doctype == "CSS Machine Capacity Profile":
		parts = [("Validated per hour", g("validated_rate_per_hour")), ("Realistic per hour", g("realistic_rate_per_hour")),
			("Nameplate per hour", g("nameplate_rate_per_hour")), ("Availability %", g("machine_availability_percent")),
			("Hours per day", g("achievable_hours_per_day"))]
	elif doc.doctype == "CSS Loss Tolerance":
		parts = [("Tolerance %", g("tolerance_percent"))]
	elif doc.doctype == "CSS Production Calendar":
		parts = [("From", g("from_date")), ("To", g("to_date")), ("Sundays included", g("include_sundays")), ("Working days", g("total_working_days"))]
	elif doc.doctype == "BOM":
		parts = [("Makes", g("quantity")), ("Active", g("is_active")), ("Default", g("is_default")),
			("Materials", ", ".join(f"{r.item_code} x {r.qty}" for r in (g("items") or [])))]
	elif doc.doctype == "CSS Production Shift Pattern":
		parts = [("Start", g("start_time")), ("End", g("end_time")), ("Break minutes", g("break_minutes")), ("Hours", g("shift_hours")),
			("Operators", g("default_available_operators")), ("Active", g("is_active")),
			("Days", ", ".join(d for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday") if g(d)))]
	elif doc.doctype == "CSS Downtime Reason":
		parts = [("Category", g("category")), ("Enabled", g("is_enabled"))]
	elif doc.doctype == "CSS KPI Definition":
		parts = [("Target", g("target_value")), ("Lower is better", g("lower_is_better")), ("Enabled", g("is_enabled")), ("Unit", g("unit"))]
	elif doc.doctype == "Item":
		parts = [("Name", g("item_name")), ("Unit", g("stock_uom")), ("Stock item", g("is_stock_item")), ("Disabled", g("disabled")),
			("Lead time days", g("lead_time_days")), ("Safety stock", g("safety_stock")), ("Negative stock allowed", g("allow_negative_stock"))]
	elif doc.doctype == "Workstation":
		parts = [("Production capacity", g("production_capacity")), ("Status", g("status")), ("Hour rate", g("hour_rate"))]
	elif doc.doctype == "Warehouse":
		parts = [("Disabled", g("disabled")), ("Group", g("is_group")), ("Parent", g("parent_warehouse"))]
	elif doc.doctype == "UOM":
		parts = [("Enabled", g("enabled")), ("Whole numbers only", g("must_be_whole_number"))]
	else:
		stages = [f"{s.inspection_type}{'' if s.is_required else ' (optional)'}" for s in (g("inspection_stages") or [])]
		parts = [("Status", g("status")), ("Stages", ", ".join(stages))]
	return "; ".join(f"{k}: {v}" for k, v in parts if v not in (None, ""))


def _values(doc):
	out = {k: str(doc.get(k) or "") for k in FIELDS}
	if doc.doctype == "BOM":
		out["item_code"] = str(doc.get("item") or "")
	if doc.doctype == "Item":
		out["item_code"] = str(doc.name)
	if doc.doctype == "CSS Production Calendar":
		out["valid_from"], out["valid_to"] = str(doc.get("from_date") or ""), str(doc.get("to_date") or "")
	out.update(source_doctype=doc.doctype, source_name=doc.name, figures=figures_for(doc))
	return out


def fingerprint(values):
	keys = ("source_doctype", "source_name", "company", "item_code", "workstation", "css_organizational_unit", "valid_from", "valid_to", "figures", "event")
	return hashlib.sha256(json.dumps({k: str(values.get(k) or "") for k in keys}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _write(doc, event, changed_on, changed_by):
	v = _values(doc)
	v["event"] = event
	row = frappe.get_doc({
		"doctype": "CSS Rule History", "rule_type": LABELS[doc.doctype], "source_doctype": doc.doctype, "source_name": doc.name,
		"event": event, "changed_on": changed_on, "changed_by": changed_by, "company": v["company"], "item_code": v["item_code"],
		"workstation": v["workstation"], "organizational_unit": v["css_organizational_unit"],
		"valid_from": v["valid_from"] or None, "valid_to": v["valid_to"] or None, "figures": v["figures"], "snapshot_hash": fingerprint(v),
	})
	row.flags.from_history_service = True
	row.insert(ignore_permissions=True)
	return row


def _history_ready():
	return frappe.db.table_exists("CSS Rule History")


def record_change(doc, method=None):
	"""For records edited in place: add a line only when a recorded figure really changed."""
	if frappe.flags.in_import or not _history_ready():
		return
	figures = figures_for(doc)
	last = frappe.get_all("CSS Rule History", filters={"source_doctype": doc.doctype, "source_name": doc.name}, fields=["event", "figures"],
		order_by="changed_on desc, creation desc", limit=1)
	if last and last[0].event != "Withdrawn" and (last[0].figures or "") == figures:
		return
	_write(doc, "Changed" if last else "Created", now_datetime(), frappe.session.user)


def record_deleted(doc, method=None):
	if _history_ready() and frappe.db.exists("CSS Rule History", {"source_doctype": doc.doctype, "source_name": doc.name}):
		_write(doc, "Withdrawn", now_datetime(), frappe.session.user)


def record_in_force(doc, method=None):
	_write(doc, "In force", now_datetime(), frappe.session.user)


def record_withdrawn(doc, method=None):
	_write(doc, "Withdrawn", now_datetime(), frappe.session.user)


def ensure_baseline():
	"""Give every submitted record that has no history one Baseline line. Safe to run repeatedly."""
	have = {(r.source_doctype, r.source_name) for r in frappe.get_all("CSS Rule History", fields=["source_doctype", "source_name"])}
	made = 0
	for doctype in (*KINDS, *MASTERS):
		if not frappe.db.exists("DocType", doctype):
			continue
		filters = {"docstatus": 1} if doctype in KINDS else {}
		for name in frappe.get_all(doctype, filters=filters, pluck="name"):
			if (doctype, name) in have:
				continue
			doc = frappe.get_doc(doctype, name)
			_write(doc, "Baseline", doc.modified, doc.modified_by)
			made += 1
	return made


def verify_line(row):
	v = dict(row)
	v["css_organizational_unit"] = row.get("organizational_unit")
	return fingerprint(v) == row["snapshot_hash"]


def rules_as_of(as_of, company=None, kind=None):
	"""What was in force on ``as_of``, as it was recorded by the end of that day."""
	day = getdate(as_of)
	filters = {"changed_on": ["<", get_datetime(add_days(day, 1))]}
	if company:
		filters["company"] = company
	if kind:
		filters["source_doctype"] = kind
	lines = frappe.get_all("CSS Rule History", filters=filters, order_by="changed_on asc, name asc",
		fields=["name", "rule_type", "source_doctype", "source_name", "event", "changed_on", "changed_by", "company", "item_code",
			"workstation", "organizational_unit", "valid_from", "valid_to", "figures", "snapshot_hash"])
	latest = {}
	for line in lines:
		latest[(line["source_doctype"], line["source_name"])] = line
	out = []
	for line in latest.values():
		if line["event"] == "Withdrawn":
			continue
		if line["valid_from"] and getdate(line["valid_from"]) > day:
			continue
		if line["valid_to"] and getdate(line["valid_to"]) < day:
			continue
		out.append(line)
	return sorted(out, key=lambda r: (r["rule_type"], r["company"] or "", r["item_code"] or "", r["workstation"] or "", r["source_name"]))


def require_manager():
	if not set(frappe.get_roles()).intersection(ADMIN_ROLES | {"CSS Auditor"}):
		frappe.throw(_("Only CSS Core Managers and System Managers can read rate and limit history."), frappe.PermissionError)
