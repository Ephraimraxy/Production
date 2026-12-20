"""Standard drop-down reasons for machine stops (from the operations meeting)."""

DEFAULT_DOWNTIME_REASONS = {
	"Power": ["Grid outage", "Generator failure", "Fuel shortage"],
	"Machine": ["Mechanical fault", "Electrical fault", "Breakdown awaiting repair"],
	"Raw Material": ["Shortage", "Delayed delivery", "Poor quality"],
	"Workforce": ["Operator shortage", "Absenteeism"],
	"Safety": ["Accident", "Unsafe condition"],
	"Quality": ["Failed inspection", "Contamination"],
	"Operations": ["Changeover", "Cleaning", "Planned shutdown"],
	"External": ["Weather", "Transport", "Supplier delay"],
}


def default_reason_rows():
	return [
		{"reason_name": f"{category}: {reason}", "category": category}
		for category, reasons in DEFAULT_DOWNTIME_REASONS.items()
		for reason in reasons
	]


def ensure_downtime_reasons():
	"""Create the standard reasons that do not exist yet. Existing records are never changed."""
	import frappe

	created = 0
	for row in default_reason_rows():
		if frappe.db.exists("CSS Downtime Reason", row["reason_name"]):
			continue
		frappe.get_doc({"doctype": "CSS Downtime Reason", "is_enabled": 1, **row}).insert(
			ignore_permissions=True
		)
		created += 1
	return created
