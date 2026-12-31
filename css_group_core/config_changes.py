"""Who changed which operating setting, and when: from the change log Frappe keeps for each setting record."""

import json

import frappe
from frappe import _

from css_group_core.organizational_unit_admin import ADMIN_ROLES

TRACKED = (
	"CSS Production Shift Pattern", "CSS Production Calendar", "CSS Downtime Reason", "CSS Maintenance Event", "CSS Safety Checklist Template",
	"CSS KPI Definition", "CSS Policy Settings", "CSS Attendance Settings", "CSS Release Readiness", "Item", "Workstation", "BOM", "Warehouse", "UOM",
)


def require_reader():
	if frappe.session.user != "Administrator" and not (set(frappe.get_roles()) & (ADMIN_ROLES | {"CSS Auditor"})):
		frappe.throw(_("Only administrators and auditors can see the change log of settings."), frappe.PermissionError)


def describe(data):
	"""Turn a Version record's stored change into short readable lines."""
	try:
		d = json.loads(data or "{}")
	except ValueError:
		return ""
	parts = [f"{c[0]}: {c[1]} -> {c[2]}" for c in d.get("changed", [])[:6] if len(c) >= 3]
	for label, key in (("added", "added"), ("removed", "removed")):
		if d.get(key):
			parts.append(f"{label} {len(d[key])} row(s)")
	if d.get("row_changed"):
		parts.append(f"changed {len(d['row_changed'])} row(s)")
	return "; ".join(str(p)[:120] for p in parts)


def rows(from_date, to_date, doctype=None):
	require_reader()
	known = [d for d in TRACKED if frappe.db.exists("DocType", d)]
	if doctype:
		known = [d for d in known if d == doctype]
	if not known:
		return []
	versions = frappe.db.sql(
		"""select creation, owner, ref_doctype, docname, data from `tabVersion`
		where ref_doctype in %(d)s and date(creation) between %(a)s and %(b)s order by creation desc limit 1000""",
		{"d": tuple(known), "a": from_date, "b": to_date}, as_dict=True)
	return [{"when": v.creation, "who": v.owner, "doctype": v.ref_doctype, "record": v.docname, "change": describe(v.data)} for v in versions]
