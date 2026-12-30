"""History of the organizational tree: who changed which unit, when and why, and the tree as it stood on a past date.

Every structural change to a unit adds an immutable history line with a fingerprint. Units that existed before history
began get one Baseline line, dated when they were last modified, so history is complete from that date onward.
"""

import hashlib
import json

import frappe
from frappe import _
from frappe.utils import add_days, get_datetime, getdate, now_datetime

from css_group_core.organizational_unit_admin import ADMIN_ROLES, STRUCTURAL_FIELDS

SNAPSHOT_FIELDS = ("unit_name", "unit_type", "parent_unit", "company", "is_active")


def fingerprint(unit, values):
	payload = {"unit": unit, **{k: (values.get(k) or "") if k != "is_active" else int(bool(values.get(k))) for k in SNAPSHOT_FIELDS}}
	return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _write(unit, event, values, changed_on, changed_by, reason):
	row = frappe.get_doc(
		{
			"doctype": "CSS Organizational Unit History",
			"unit": unit,
			"event": event,
			"changed_on": changed_on,
			"changed_by": changed_by,
			"change_reason": reason,
			"unit_name": values.get("unit_name"),
			"unit_type": values.get("unit_type"),
			"parent_unit": values.get("parent_unit"),
			"company": values.get("company"),
			"is_active": int(bool(values.get("is_active"))),
			"snapshot_hash": fingerprint(unit, values),
		}
	)
	row.flags.from_history_service = True
	row.insert(ignore_permissions=True)
	return row


def record_unit_history(doc, method=None):
	"""Called after a unit is saved. Writes a line only when the structure actually changed."""
	if doc.flags.get("in_history_baseline"):
		return
	before = doc.get_doc_before_save()
	if before is None:
		_write(doc.name, "Created", doc, now_datetime(), frappe.session.user, doc.get("change_reason") or _("Unit created"))
		return
	if any(before.get(f) != doc.get(f) for f in STRUCTURAL_FIELDS):
		_write(doc.name, "Changed", doc, now_datetime(), frappe.session.user, doc.get("change_reason"))


def ensure_baseline():
	"""Give every unit that has no history one Baseline line. Safe to run repeatedly."""
	have = set(frappe.get_all("CSS Organizational Unit History", pluck="unit"))
	made = 0
	for unit in frappe.get_all("CSS Organizational Unit", fields=["name", "modified", "modified_by", *SNAPSHOT_FIELDS]):
		if unit.name in have:
			continue
		_write(unit.name, "Baseline", unit, unit.modified, unit.modified_by,
			_("Recorded when organization history began; earlier changes are not known."))
		made += 1
	return made


def verify_line(row):
	"""True when a history line still matches its fingerprint (it has not been altered in the database)."""
	return fingerprint(row["unit"], row) == row["snapshot_hash"]


def structure_as_of(as_of, company=None):
	"""The tree as it stood at the end of ``as_of``: the latest line for each unit on or before that day."""
	cutoff = get_datetime(add_days(getdate(as_of), 1))
	filters = {"changed_on": ["<", cutoff]}
	if company:
		filters["company"] = company
	lines = frappe.get_all(
		"CSS Organizational Unit History",
		filters=filters,
		fields=["name", "unit", "event", "changed_on", "changed_by", "change_reason", "unit_name", "unit_type", "parent_unit", "company",
			"is_active", "snapshot_hash"],
		order_by="changed_on asc, name asc",
	)
	latest = {}
	for line in lines:
		latest[line["unit"]] = line
	return sorted(latest.values(), key=lambda r: (r["company"] or "", r["parent_unit"] or "", r["unit"]))


def require_manager():
	if not set(frappe.get_roles()).intersection(ADMIN_ROLES | {"CSS Auditor"}):
		frappe.throw(_("Only CSS Core Managers and System Managers can read organization history."), frappe.PermissionError)


@frappe.whitelist()
def get_structure_as_of(as_of, company=None):
	require_manager()
	rows = structure_as_of(as_of, company)
	for r in rows:
		r["intact"] = verify_line(r)
	return rows
