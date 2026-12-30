"""Reorder points and stock turnover from the stock the system already holds. Read only.

Reorder point = daily use x lead time + safety stock. Daily use is the average outgoing stock over the last days (default 30).
Lead time and safety stock are the ones set on each item; where lead time is missing the row says so and never guesses.
"""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from css_group_core.operational_controls import calculate_inventory_turnover
from css_group_core.organizational_unit_admin import ADMIN_ROLES

USE_DAYS = 30
LOW_FACTOR = 1.5


def reorder_status(stock, daily_use, lead_time_days, safety_stock):
	"""Pure rule. Returns (reorder_point, days_left, status)."""
	stock, daily_use, lead, safety = flt(stock), flt(daily_use), flt(lead_time_days), flt(safety_stock)
	if daily_use <= 0:
		return safety, None, "No recent use"
	point = daily_use * lead + safety
	days_left = stock / daily_use
	if lead <= 0 and safety <= 0:
		return point, days_left, "Set lead time"
	if stock <= point:
		return point, days_left, "Reorder now"
	if stock <= point * LOW_FACTOR:
		return point, days_left, "Getting low"
	return point, days_left, "OK"


def _warehouses(company):
	return frappe.get_all("Warehouse", filters={"company": company, "is_group": 0}, pluck="name")


def _stock_by_item(warehouses):
	if not warehouses:
		return {}
	rows = frappe.db.sql(
		"""select item_code, sum(actual_qty) as qty, sum(stock_value) as value from `tabBin`
		where warehouse in %(w)s group by item_code""", {"w": tuple(warehouses)}, as_dict=True)
	return {r.item_code: r for r in rows}


def _use_by_item(warehouses, days):
	if not warehouses:
		return {}
	start = add_days(getdate(nowdate()), -days)
	rows = frappe.db.sql(
		"""select item_code, sum(-actual_qty) as used, sum(-stock_value_difference) as used_value
		from `tabStock Ledger Entry`
		where warehouse in %(w)s and actual_qty < 0 and is_cancelled = 0 and posting_date >= %(d)s
		group by item_code""", {"w": tuple(warehouses), "d": start}, as_dict=True)
	return {r.item_code: r for r in rows}


def require_reader():
	if frappe.session.user != "Administrator" and not (set(frappe.get_roles()) & (ADMIN_ROLES | {"Stock User", "Stock Manager", "CSS Auditor"})):
		frappe.throw(_("You do not have access to stock reports."), frappe.PermissionError)


def reorder_rows(company, days=USE_DAYS):
	warehouses = _warehouses(company)
	stock, use = _stock_by_item(warehouses), _use_by_item(warehouses, days)
	item_codes = set(stock) | set(use)
	if not item_codes:
		return []
	items = {i.name: i for i in frappe.get_all("Item", filters={"name": ["in", list(item_codes)], "is_stock_item": 1, "disabled": 0},
		fields=["name", "item_name", "stock_uom", "lead_time_days", "safety_stock"])}
	rows = []
	for code, item in items.items():
		qty = flt(stock[code].qty) if code in stock else 0
		daily = flt(use[code].used) / days if code in use else 0
		point, days_left, status = reorder_status(qty, daily, item.lead_time_days, item.safety_stock)
		rows.append({"item_code": code, "item_name": item.item_name, "uom": item.stock_uom, "stock": qty, "daily_use": round(daily, 3),
			"days_left": None if days_left is None else round(days_left, 1), "lead_time_days": flt(item.lead_time_days),
			"safety_stock": flt(item.safety_stock), "reorder_point": round(point, 3), "status": status,
			"shortfall": round(max(point - qty, 0), 3) if status in ("Reorder now",) else 0})
	order = {"Reorder now": 0, "Getting low": 1, "Set lead time": 2, "OK": 3, "No recent use": 4}
	return sorted(rows, key=lambda r: (order[r["status"]], r["item_code"]))


def items_to_reorder(company):
	return sum(1 for r in reorder_rows(company) if r["status"] == "Reorder now")


def turnover_rows(company, days=365):
	warehouses = _warehouses(company)
	stock, use = _stock_by_item(warehouses), _use_by_item(warehouses, days)
	names = {i.name: i.item_name for i in frappe.get_all("Item", filters={"name": ["in", list(set(stock) | set(use)) or [""]]}, fields=["name", "item_name"])}
	rows, total_use, total_avg = [], 0.0, 0.0
	for code in sorted(set(stock) | set(use)):
		consumed = flt(use[code].used_value) if code in use else 0
		average = flt(stock[code].value) if code in stock else 0
		if consumed <= 0 or average <= 0:
			continue
		result = calculate_inventory_turnover(consumed, average)
		rows.append({"item_code": code, "item_name": names.get(code), "consumed_value": round(consumed, 2), "stock_value": round(average, 2),
			"turnover": round(result["inventory_turnover"], 2), "days_in_inventory": round(result["days_in_inventory"], 1)})
		total_use += consumed
		total_avg += average
	if total_avg > 0:
		whole = calculate_inventory_turnover(total_use, total_avg)
		rows.append({"item_code": _("All items"), "item_name": "", "consumed_value": round(total_use, 2), "stock_value": round(total_avg, 2),
			"turnover": round(whole["inventory_turnover"], 2), "days_in_inventory": round(whole["days_in_inventory"], 1)})
	return rows
