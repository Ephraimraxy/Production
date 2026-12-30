import frappe
from frappe import _

from css_group_core import workforce
from css_group_core.assistant_tools import default_company


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company = filters.get("company") or default_company()
	end = filters.get("to_date") or frappe.utils.nowdate()
	start = filters.get("from_date") or frappe.utils.add_days(end, -29)
	rows = workforce.staffing_rows(company, start, end) if company else []
	message = _("Compares the average crew on each machine with the operators needed per shift. Only submitted runs count. Machines with no operators-needed figure are marked so; set it on the machine's capacity profile.")
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Machine"), "fieldname": "workstation", "fieldtype": "Data", "width": 160},
		{"label": _("Runs"), "fieldname": "runs", "fieldtype": "Int", "width": 70},
		{"label": _("Average crew"), "fieldname": "average_crew", "fieldtype": "Float", "width": 100},
		{"label": _("Operators needed"), "fieldname": "operators_needed", "fieldtype": "Float", "width": 120},
		{"label": _("Advice"), "fieldname": "advice", "fieldtype": "Data", "width": 190},
		{"label": _("Output vs plan %"), "fieldname": "attainment", "fieldtype": "Float", "width": 120},
		{"label": _("Units per person-hour"), "fieldname": "per_person_hour", "fieldtype": "Float", "width": 150},
		{"label": _("Good output"), "fieldname": "good_output", "fieldtype": "Float", "width": 110},
		{"label": _("Planned"), "fieldname": "planned_output", "fieldtype": "Float", "width": 100},
	]
