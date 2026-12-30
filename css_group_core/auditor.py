"""The independent auditor: can open and inspect any record and its history, and can change nothing.

The role gets read, report, export and print only. It sees every unit (that is the point of independence), but the
rules that stop anyone else from editing across units still apply: reading is widened, writing never is.
"""

import frappe

ROLE = "CSS Auditor"
READ_PTYPES = (None, "read", "report", "export", "print", "select", "email")
ERPNEXT_READ = (
	"Company", "Item", "Item Group", "Warehouse", "Workstation", "BOM", "Work Order", "Job Card", "Stock Entry", "Stock Ledger Entry",
	"Batch", "Asset", "Asset Maintenance Log", "Maintenance Schedule", "Maintenance Visit", "Quality Inspection", "Production Plan",
	"Material Request", "Purchase Receipt", "Routing", "Shift Type", "Employee",
)


def is_auditor(user=None):
	return ROLE in frappe.get_roles(user or frappe.session.user)


def sees_every_unit(user, ptype=None):
	"""True when this person is an auditor asking only to look."""
	return is_auditor(user) and ptype in READ_PTYPES


def ensure_auditor_permissions():
	"""Read-only access to the ERPNext records behind the CSS ones, and to any CSS record type whose rules were customised. (Other CSS doctypes carry the role in their own definition.) Safe to repeat."""
	from frappe.permissions import setup_custom_perms

	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(ignore_permissions=True)
	made = 0
	customised = set(frappe.get_all("Custom DocPerm", filters={"parent": ["like", "CSS %"]}, pluck="parent"))
	for doctype in [*ERPNEXT_READ, *sorted(customised)]:
		if not frappe.db.exists("DocType", doctype) or frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": ROLE, "permlevel": 0}):
			continue
		if not doctype.startswith("CSS ") and any(p.role == ROLE and p.permlevel == 0 for p in frappe.get_meta(doctype).permissions):
			continue
		setup_custom_perms(doctype)
		row = {"doctype": "Custom DocPerm", "parent": doctype, "parenttype": "DocType", "parentfield": "permissions", "role": ROLE,
			"permlevel": 0, "read": 1, "export": 1, "print": 1}
		if not frappe.get_meta(doctype).issingle:
			row["report"] = 1
		frappe.get_doc(row).insert(ignore_permissions=True)
		made += 1
	frappe.clear_cache()
	return made
