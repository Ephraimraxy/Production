"""The pre-shift ready check: machine, materials, workers and safety confirmed by a supervisor before the work is reported.

Switched on or off by an administrator in Policy Settings. When on, a run cannot be submitted without a confirmed check
for the same machine, day and shift.
"""

import frappe
from frappe import _

CHECKS = (("machine_ready", "The machine is ready and safe to run"), ("materials_ready", "The materials are here and match the recipe"),
	("workers_ready", "The workers are present and fit for duty"), ("safety_ready", "The safety checks are done"))


def is_required():
	return bool(frappe.db.exists("DocType", "CSS Policy Settings") and frappe.db.get_single_value("CSS Policy Settings", "require_shift_ready_check"))


def find_check(company, workstation, shift_date, shift_pattern):
	filters = {"company": company, "workstation": workstation, "shift_date": shift_date, "docstatus": 1}
	if shift_pattern:
		filters["shift_pattern"] = shift_pattern
	return frappe.db.get_value("CSS Shift Readiness Check", filters, "name")


def require_check(run, method=None):
	"""Called before a run is submitted."""
	if not is_required():
		return
	if not find_check(run.company, run.workstation, run.shift_date, run.get("shift_pattern")):
		frappe.throw(_("Confirm the pre-shift ready check for {0} on {1} before submitting this run. Open Shift Readiness Check and press Submit once everything is ready.").format(
			run.workstation, run.shift_date))
