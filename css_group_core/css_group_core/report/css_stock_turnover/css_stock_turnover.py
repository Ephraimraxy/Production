import frappe
from frappe import _

from css_group_core import stock_controls
from css_group_core.assistant_tools import default_company


def execute(filters=None):
	filters = frappe._dict(filters or {})
	stock_controls.require_reader()
	company = filters.get("company") or default_company()
	if not company:
		return get_columns(), [], _("There is no company yet.")
	rows = stock_controls.turnover_rows(company)
	message = _("Turnover = value used in the last 365 days divided by the value in stock now. Stock now is used as the average, so the figure is an estimate until a year of history exists.")
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Data", "width": 160},
		{"label": _("Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 190},
		{"label": _("Value used (365 days)"), "fieldname": "consumed_value", "fieldtype": "Currency", "width": 150},
		{"label": _("Value in stock now"), "fieldname": "stock_value", "fieldtype": "Currency", "width": 140},
		{"label": _("Turnover (times a year)"), "fieldname": "turnover", "fieldtype": "Float", "width": 150},
		{"label": _("Days in stock"), "fieldname": "days_in_inventory", "fieldtype": "Float", "width": 110},
	]
