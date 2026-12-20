RESPONSES = ("Yes", "No", "N/A")


def summarise_checklist(rows):
	"""rows: list of {"response": Yes/No/N/A, "critical": bool}. Returns readiness."""
	if not rows:
		raise ValueError("Add at least one checklist item.")
	failed = critical_failed = answered = 0
	for row in rows:
		response = row.get("response")
		if response not in RESPONSES:
			raise ValueError("Every checklist item needs Yes, No or N/A.")
		if response == "N/A":
			continue
		answered += 1
		if response == "No":
			failed += 1
			if row.get("critical"):
				critical_failed += 1
	if answered == 0:
		raise ValueError("At least one item must be answered Yes or No.")
	status = "Not Ready" if critical_failed else ("Ready With Actions" if failed else "Ready")
	return {"failed": failed, "critical_failed": critical_failed, "answered": answered, "status": status}
