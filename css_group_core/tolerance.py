"""Approved loss (unexplained output) tolerances.

A tolerance is only ever applied when CSS has approved one. With none in force, the reconciliation
engine keeps reporting every non-zero variance exactly as before.
"""

from datetime import date, datetime
from decimal import Decimal


def _as_date(value):
	if isinstance(value, datetime):
		return value.date()
	if isinstance(value, date):
		return value
	return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def validate_tolerance_values(tolerance_percent, valid_from, valid_to):
	"""Raise ValueError when a tolerance definition is not usable."""
	try:
		percent = Decimal(str(tolerance_percent if tolerance_percent is not None else ""))
	except Exception as error:
		raise ValueError("Enter the acceptable unexplained output as a number.") from error
	if not percent.is_finite() or percent < 0 or percent > 100:
		raise ValueError("The tolerance must be between 0% and 100%.")
	if not valid_from or not valid_to:
		raise ValueError("Enter both the valid-from and valid-to dates.")
	if _as_date(valid_to) < _as_date(valid_from):
		raise ValueError("Valid To cannot be before Valid From.")


def select_loss_tolerance(candidates, unit, item_code, on_date):
	"""Pick the most specific approved tolerance covering ``on_date``.

	``candidates`` is an iterable of mappings with ``name``, ``css_organizational_unit``,
	``item_code``, ``tolerance_percent``, ``valid_from`` and ``valid_to`` (already restricted to the
	company, submitted and active). Specificity: unit + product, then unit, then product, then
	company-wide. Ties on specificity are resolved to the most recent ``valid_from``, then by name,
	so the result is deterministic.
	"""
	day = _as_date(on_date)
	best = None
	best_key = None
	for row in candidates:
		if _as_date(row["valid_from"]) > day or _as_date(row["valid_to"]) < day:
			continue
		row_unit = row.get("css_organizational_unit")
		row_item = row.get("item_code")
		if row_unit and row_unit != unit:
			continue
		if row_item and row_item != item_code:
			continue
		key = (
			1 if (row_unit and row_item) else 0,
			1 if row_unit else 0,
			1 if row_item else 0,
			_as_date(row["valid_from"]).toordinal(),
			row["name"],
		)
		if best_key is None or key > best_key:
			best, best_key = row, key
	return best


def get_applicable_loss_tolerance(company, unit, item_code, on_date):
	import frappe

	candidates = frappe.get_all(
		"CSS Loss Tolerance",
		filters={"company": company, "docstatus": 1, "is_active": 1},
		fields=[
			"name",
			"css_organizational_unit",
			"item_code",
			"tolerance_percent",
			"valid_from",
			"valid_to",
		],
		ignore_permissions=True,
	)
	return select_loss_tolerance(candidates, unit, item_code, on_date)


def is_within_tolerance(unexplained_percent, tolerance_percent):
	"""True when the unexplained share is inside the approved tolerance.

	An undefined percentage (``None``, e.g. output with no theoretical output) is never within
	tolerance. The boundary is inclusive.
	"""
	if unexplained_percent is None or tolerance_percent is None:
		return False
	return abs(Decimal(str(unexplained_percent))) <= Decimal(str(tolerance_percent))
