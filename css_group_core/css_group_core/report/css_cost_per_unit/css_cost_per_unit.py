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
	message = _("Energy cost per unit produced, from the energy readings. Materials, labour and repairs are not costed here because no cost rates are recorded for them. They are never guessed.")
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Unit"), "fieldname": "unit", "fieldtype": "Data", "width": 190},
		{"label": _("Reading days"), "fieldname": "days", "fieldtype": "Int", "width": 100},
		{"label": _("Energy used (kWh)"), "fieldname": "kwh", "fieldtype": "Float", "width": 130},
		{"label": _("Energy cost"), "fieldname": "energy_cost", "fieldtype": "Currency", "width": 120},
		{"label": _("Good output"), "fieldname": "good_output", "fieldtype": "Float", "width": 110},
		{"label": _("Energy cost per unit"), "fieldname": "energy_cost_per_unit", "fieldtype": "Currency", "width": 150},
	]
