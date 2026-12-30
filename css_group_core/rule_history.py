"""History of machine rates, loss tolerances and quality specifications.

These records are approved by submitting them and changed by cancelling and amending. Each submit and each cancel adds an
immutable line with a fingerprint, so the rate or limit that applied on any past date can be shown. Records that were
already in force before history began get one Baseline line, dated when they were last modified.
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
}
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
	else:
		stages = [f"{s.inspection_type}{'' if s.is_required else ' (optional)'}" for s in (g("inspection_stages") or [])]
		parts = [("Status", g("status")), ("Stages", ", ".join(stages))]
	return "; ".join(f"{k}: {v}" for k, v in parts if v not in (None, ""))


def _values(doc):
	out = {k: str(doc.get(k) or "") for k in FIELDS}
	out.update(source_doctype=doc.doctype, source_name=doc.name, figures=figures_for(doc))
	return out


def fingerprint(values):
	keys = ("source_doctype", "source_name", "company", "item_code", "workstation", "css_organizational_unit", "valid_from", "valid_to", "figures", "event")
	return hashlib.sha256(json.dumps({k: str(values.get(k) or "") for k in keys}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _write(doc, event, changed_on, changed_by):
	v = _values(doc)
	v["event"] = event
	row = frappe.get_doc({
		"doctype": "CSS Rule History", "rule_type": KINDS[doc.doctype], "source_doctype": doc.doctype, "source_name": doc.name,
		"event": event, "changed_on": changed_on, "changed_by": changed_by, "company": v["company"], "item_code": v["item_code"],
		"workstation": v["workstation"], "organizational_unit": v["css_organizational_unit"],
		"valid_from": doc.get("valid_from"), "valid_to": doc.get("valid_to"), "figures": v["figures"], "snapshot_hash": fingerprint(v),
	})
	row.flags.from_history_service = True
	row.insert(ignore_permissions=True)
	return row


def record_in_force(doc, method=None):
	_write(doc, "In force", now_datetime(), frappe.session.user)


def record_withdrawn(doc, method=None):
	_write(doc, "Withdrawn", now_datetime(), frappe.session.user)


def ensure_baseline():
	"""Give every submitted record that has no history one Baseline line. Safe to run repeatedly."""
	have = {(r.source_doctype, r.source_name) for r in frappe.get_all("CSS Rule History", fields=["source_doctype", "source_name"])}
	made = 0
	for doctype in KINDS:
		for name in frappe.get_all(doctype, filters={"docstatus": 1}, pluck="name"):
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
