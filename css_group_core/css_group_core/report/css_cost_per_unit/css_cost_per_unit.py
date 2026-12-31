import frappe
from frappe import _

from css_group_core import workforce
from css_group_core.assistant_tools import default_company


def execute(filters=None):
	filters = frappe._dict(filters or {})
	company = filters.get("company") or default_company()
	end = filters.get("to_date") or frappe.utils.nowdate()
	start = filters.get("from_date") or frappe.utils.add_days(end, -29)
	rows = workforce.cost_rows(company, start, end) if company else []
	message = _("Cost per good unit = materials consumed + labour (person-hours x the rate you supply) + energy + repairs, divided by good output. "
		"A cost with no source is left blank and listed under Not costed, and the row says Complete: No, so a partial figure is never mistaken for a full one.")
	return get_columns(), rows, message


def get_columns():
	cur = lambda label, field, w=110: {"label": _(label), "fieldname": field, "fieldtype": "Currency", "width": w}
	return [
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Link", "options": "CSS Organizational Unit", "width": 190},
		{"label": _("Runs"), "fieldname": "runs", "fieldtype": "Int", "width": 60},
		{"label": _("Good output"), "fieldname": "good_output", "fieldtype": "Float", "width": 100},
		cur("Materials", "material_cost"), cur("Labour", "labour_cost"), cur("Energy", "energy_cost"), cur("Repairs", "repair_cost"),
		cur("Total known cost", "total_known_cost", 130), cur("Cost per unit", "cost_per_unit", 120),
		{"label": _("Complete"), "fieldname": "complete", "fieldtype": "Data", "width": 80},
		{"label": _("Not costed"), "fieldname": "not_costed", "fieldtype": "Data", "width": 320},
	]
