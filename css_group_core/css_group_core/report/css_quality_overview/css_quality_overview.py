import frappe
from frappe import _
from frappe.utils import getdate

from css_group_core.quality import get_all_permitted_rows


INSPECTION_STAGE_LABELS = {
	"Incoming": "Incoming",
	"In Process": "In Process",
	"Outgoing": "Finished Product",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	date_range = ["between", [filters.from_date, filters.to_date]]
	base_filters = {"company": filters.company}
	if filters.get("css_organizational_unit"):
		base_filters["css_organizational_unit"] = filters.css_organizational_unit
	unit_filters = {"company": filters.company}
	if filters.get("css_organizational_unit"):
		unit_filters["name"] = filters.css_organizational_unit
	units = get_all_permitted_rows(
		"CSS Organizational Unit",
		unit_filters,
		["name"],
	)
	unit_names = [unit.name for unit in units]

	inspections = get_all_permitted_rows(
		"Quality Inspection",
		{
			**base_filters,
			"docstatus": 1,
			"report_date": date_range,
		},
		["name", "inspection_type", "status", "item_code", "batch_no"],
	)
	monitoring = get_all_permitted_rows(
		"CSS Food Safety Monitoring",
		{
			**base_filters,
			"docstatus": 1,
			"observed_at": [
				"between",
				[filters.from_date, f"{filters.to_date} 23:59:59"],
			],
			"outcome": "Deviation",
		},
		["name", "quality_action", "batch_no"],
	)
	dispositions = get_all_permitted_rows(
		"CSS Quality Batch Disposition",
		{
			**base_filters,
			"docstatus": 1,
			"disposition_date": date_range,
			"disposition": ["in", ["Hold", "Reject"]],
		},
		["name", "batch_no", "inspection_type", "disposition"],
	)
	open_actions = get_all_permitted_rows(
		"Quality Action",
		{"css_organizational_unit": ["in", unit_names], "status": "Open"}
		if unit_names
		else {"name": ""},
		["name"],
	)

	action_names = (
		sorted({row.quality_action for row in monitoring if row.quality_action}) if unit_names else []
	)
	actions = []
	for start in range(0, len(action_names), 500):
		action_batch = action_names[start : start + 500]
		actions.extend(
			get_all_permitted_rows(
				"Quality Action",
				{
					"name": ["in", action_batch],
					"css_organizational_unit": ["in", unit_names],
				},
				["name", "status"],
			)
		)
	action_status = {action.name: action.status for action in actions}
	unresolved = [
		row
		for row in monitoring
		if not row.quality_action or action_status.get(row.quality_action) != "Completed"
	]

	data = build_rows(inspections, monitoring, dispositions, open_actions, unresolved)
	return get_columns(), data


def validate_filters(filters):
	if not filters.get("company") or not filters.get("from_date") or not filters.get("to_date"):
		frappe.throw(_("Company, From Date, and To Date are required."))
	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date."))


def get_columns():
	return [
		{"label": _("Metric"), "fieldname": "metric", "fieldtype": "Data", "width": 220},
		{"label": _("Inspection Stage"), "fieldname": "stage", "fieldtype": "Data", "width": 150},
		{"label": _("Total"), "fieldname": "total", "fieldtype": "Int", "width": 90},
		{
			"label": _("Rejected / Unresolved"),
			"fieldname": "exceptions",
			"fieldtype": "Int",
			"width": 150,
		},
		{"label": _("Rejection Rate (%)"), "fieldname": "rate", "fieldtype": "Percent", "width": 130},
		{
			"label": _("Quality Inspection"),
			"fieldname": "quality_inspection",
			"fieldtype": "Link",
			"options": "Quality Inspection",
			"width": 170,
		},
		{
			"label": _("Food Safety Monitoring"),
			"fieldname": "food_safety_monitoring",
			"fieldtype": "Link",
			"options": "CSS Food Safety Monitoring",
			"width": 190,
		},
		{
			"label": _("Batch Disposition"),
			"fieldname": "batch_disposition",
			"fieldtype": "Link",
			"options": "CSS Quality Batch Disposition",
			"width": 180,
		},
		{
			"label": _("Quality Action"),
			"fieldname": "quality_action",
			"fieldtype": "Link",
			"options": "Quality Action",
			"width": 160,
		},
	]


def build_rows(inspections, monitoring, dispositions, open_actions, unresolved):
	rows = []
	for stage, label in INSPECTION_STAGE_LABELS.items():
		stage_inspections = [row for row in inspections if row.inspection_type == stage]
		rejected = [row for row in stage_inspections if row.status == "Rejected"]
		rows.append(
			{
				"metric": _("Inspection Summary"),
				"stage": _(label),
				"total": len(stage_inspections),
				"exceptions": len(rejected),
				"rate": round(len(rejected) * 100 / len(stage_inspections), 2)
				if stage_inspections
				else 0,
			}
		)
		rows.extend(
			{
				"metric": _("Rejected Inspection"),
				"stage": _(label),
				"quality_inspection": inspection.name,
				"exceptions": 1,
			}
			for inspection in rejected
		)

	rows.append(
		{
			"metric": _("Food Safety Deviations"),
			"total": len(monitoring),
			"exceptions": len(unresolved),
		}
	)
	rows.extend(
		{
			"metric": _("Food Safety Deviation"),
			"food_safety_monitoring": row.name,
			"quality_action": row.quality_action,
			"exceptions": int(row in unresolved),
		}
		for row in monitoring
	)

	rows.append(
		{
			"metric": _("Current Open Quality Actions"),
			"total": len(open_actions),
			"exceptions": len(open_actions),
		}
	)
	rows.extend(
		{"metric": _("Open Quality Action"), "quality_action": action.name, "exceptions": 1}
		for action in open_actions
	)

	holds = [row for row in dispositions if row.disposition == "Hold"]
	rejections = [row for row in dispositions if row.disposition == "Reject"]
	rows.append(
		{
			"metric": _("Batch Dispositions"),
			"total": len(dispositions),
			"exceptions": len(holds) + len(rejections),
		}
	)
	rows.extend(
		{
			"metric": _("Batch {0}").format(_(row.disposition)),
			"stage": _(INSPECTION_STAGE_LABELS[row.inspection_type]),
			"batch_disposition": row.name,
			"exceptions": 1,
		}
		for row in holds + rejections
	)
	return rows
