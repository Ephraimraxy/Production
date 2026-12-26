from datetime import date


def check_substitution(approvals, planned_item, used_item, used_qty, planned_qty, on_date):
	"""Return (allowed, message). Using the planned item is always allowed.

	``approvals`` are submitted records: {"item","substitute_item","ratio","valid_from","valid_to"}
	where ratio = substitute quantity needed per 1 of the original.
	"""
	if used_item == planned_item:
		return True, "Planned material."
	on_date = on_date if isinstance(on_date, date) else date.fromisoformat(str(on_date))
	for row in approvals:
		if row["item"] != planned_item or row["substitute_item"] != used_item:
			continue
		if row["valid_from"] and on_date < row["valid_from"]:
			continue
		if row["valid_to"] and on_date > row["valid_to"]:
			continue
		expected = float(planned_qty) * float(row["ratio"])
		if expected and abs(float(used_qty) - expected) / expected > 0.05:
			return False, f"Approved ratio needs about {expected:g}; {float(used_qty):g} was used."
		return True, "Approved substitute."
	return False, f"{used_item} is not an approved substitute for {planned_item}."


def find_approved_substitute(approvals, used_item, planned_items, on_date):
	"""Return the planned item that ``used_item`` legitimately replaces, or None."""
	on_date = on_date if isinstance(on_date, date) else date.fromisoformat(str(on_date))
	for row in approvals:
		if row["substitute_item"] != used_item or row["item"] not in planned_items:
			continue
		if row["valid_from"] and on_date < row["valid_from"]:
			continue
		if row["valid_to"] and on_date > row["valid_to"]:
			continue
		return row["item"]
	return None


def unplanned_items(used_items, planned_items):
	return sorted(set(used_items) - set(planned_items))


def validate_stock_entry_substitutes(doc, method=None):
	"""Stock Entry hook: materials issued to a Work Order that are not on its list must be an approved
	substitute for something that is. Finished/by-product rows and returns are not checked.
	Manufacture entries (which consume materials too) are checked on their source rows."""
	import frappe

	purpose = doc.get("purpose")
	if purpose not in ("Material Transfer for Manufacture", "Material Consumption for Manufacture", "Manufacture"):
		return
	if not doc.get("work_order") or doc.get("is_return"):
		return
	planned = {
		row.item_code
		for row in frappe.get_all(
			"Work Order Item", filters={"parent": doc.work_order}, fields=["item_code"], ignore_permissions=True
		)
	}
	# A Work Order with no listed materials is not a blank cheque: anything issued to it needs an approval.
	# A Manufacture entry also lists what it makes: only the rows that take stock out are materials used.
	issued = [
		row.item_code
		for row in doc.items
		if not (row.get("is_finished_item") or row.get("is_scrap_item"))
		and (purpose != "Manufacture" or row.get("s_warehouse"))
	]
	extra = unplanned_items(issued, planned)
	if not extra:
		return
	approvals = frappe.get_all(
		"CSS Substitution Approval",
		filters={"docstatus": 1, "company": doc.company},
		fields=["item", "substitute_item", "ratio", "valid_from", "valid_to"],
		ignore_permissions=True,
	)
	for item in extra:
		if not find_approved_substitute(approvals, item, planned, doc.posting_date):
			frappe.throw(
				f"{item} is not on Work Order {doc.work_order} and has no approved substitution for "
				f"{doc.posting_date}. Ask for a Substitution Approval first."
			)
