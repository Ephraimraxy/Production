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
