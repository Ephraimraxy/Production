import frappe


@frappe.whitelist()
def review_offline_entry(name, action, note=None):
	"""A supervisor marks an inbox entry Applied or Rejected. Rejection needs a reason."""
	frappe.only_for(("CSS Core Manager", "System Manager"))
	if action not in ("Applied", "Rejected"):
		frappe.throw("Action must be Applied or Rejected.")
	if action == "Rejected" and not (note or "").strip():
		frappe.throw("Give a reason when rejecting an entry.")
	doc = frappe.get_doc("CSS Offline Entry", name)
	if doc.status != "Pending Review":
		frappe.throw(f"This entry is already {doc.status}.")
	doc.status = action
	doc.review_note = note
	doc.save()
	return doc.status
