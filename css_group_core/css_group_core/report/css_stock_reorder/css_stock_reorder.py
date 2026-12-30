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
	rows = stock_controls.reorder_rows(company)
	now = sum(1 for r in rows if r["status"] == "Reorder now")
	missing = sum(1 for r in rows if r["status"] == "Set lead time")
	message = _("{0} items are at or below their reorder point. Daily use is the average over the last {1} days.").format(now, stock_controls.USE_DAYS)
	if missing:
		message += " " + _("{0} items have no lead time or safety stock set, so no reorder point can be trusted for them: set both on the item.").format(missing)
	return get_columns(), rows, message


def get_columns():
	return [
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 150},
		{"label": _("Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 170},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 110},
		{"label": _("In stock"), "fieldname": "stock", "fieldtype": "Float", "width": 100},
		{"label": _("Unit"), "fieldname": "uom", "fieldtype": "Data", "width": 60},
		{"label": _("Used per day"), "fieldname": "daily_use", "fieldtype": "Float", "width": 100},
		{"label": _("Days left"), "fieldname": "days_left", "fieldtype": "Float", "width": 80},
		{"label": _("Lead time (days)"), "fieldname": "lead_time_days", "fieldtype": "Float", "width": 110},
		{"label": _("Safety stock"), "fieldname": "safety_stock", "fieldtype": "Float", "width": 100},
		{"label": _("Reorder point"), "fieldname": "reorder_point", "fieldtype": "Float", "width": 110},
		{"label": _("Short by"), "fieldname": "shortfall", "fieldtype": "Float", "width": 90},
	]
