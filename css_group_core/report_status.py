"""The one status a report carries: Draft, Submitted, Under review, Flagged, Approved or Returned.

A draft run is not an achievement. A submitted run waits for its reconciliation; a reconciliation that is drafted is under review;
integrity flags or reconciliation exceptions make it Flagged; a submitted reconciliation makes it Approved; cancelling the run or its
reconciliation sends it back (Returned).
"""

import frappe
from frappe import _

LADDER = ("Draft", "Submitted", "Under review", "Flagged", "Approved", "Returned")


def report_status(run_docstatus, flag_count=0, recon=None):
	"""Pure rule. ``recon`` is None or {"docstatus": 0/1/2, "exceptions": n} for the run's latest reconciliation."""
	if run_docstatus == 2:
		return "Returned"
	if run_docstatus == 0:
		return "Draft"
	if recon and recon.get("docstatus") == 1:
		return "Approved"
	if recon and recon.get("docstatus") == 2:
		return "Returned"
	if (flag_count or 0) > 0 or (recon and recon.get("exceptions")):
		return "Flagged"
	if recon:
		return "Under review"
	return "Submitted"


def statuses_for(run_rows):
	"""run_rows: dicts with name, docstatus, integrity_flag_count. Returns {name: status}."""
	names = [r["name"] for r in run_rows]
	recons = {}
	if names:
		for rc in frappe.get_all("CSS Production Reconciliation", filters={"production_run": ["in", names]},
				fields=["name", "production_run", "docstatus", "creation"], order_by="creation asc"):
			recons[rc.production_run] = {"docstatus": rc.docstatus, "name": rc.name}
		counts = {}
		if recons:
			for row in frappe.db.sql("select parent, count(*) from `tabCSS Production Reconciliation Exception` where parent in %s group by parent",
					(tuple(v["name"] for v in recons.values()),)):
				counts[row[0]] = row[1]
			for v in recons.values():
				v["exceptions"] = counts.get(v["name"], 0)
	return {r["name"]: report_status(r.get("docstatus", 1), r.get("integrity_flag_count"), recons.get(r["name"])) for r in run_rows}


@frappe.whitelist()
def get_run_status(run):
	doc = frappe.get_doc("CSS Manufacturing Run", run)
	doc.check_permission("read")
	return statuses_for([{"name": doc.name, "docstatus": doc.docstatus, "integrity_flag_count": doc.integrity_flag_count}])[doc.name]


def counts(run_rows):
	out = {k: 0 for k in LADDER}
	for status in statuses_for(run_rows).values():
		out[status] += 1
	return out
