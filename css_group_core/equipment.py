import re

CODE_PATTERN = re.compile(r"^CSS-[A-Z]{2,4}-[A-Z]{2,4}-\d{3,}$")


def validate_equipment_code(code):
	"""Unique equipment code format, e.g. CSS-FM-MCH-001 (site-type-number)."""
	code = (code or "").strip().upper()
	if not CODE_PATTERN.match(code):
		raise ValueError("Equipment code must look like CSS-FM-MCH-001.")
	return code


def validate_lifecycle(warranty_expiry, purchase_date, lifespan_years, replacement_years):
	if warranty_expiry and purchase_date and warranty_expiry < purchase_date:
		raise ValueError("Warranty cannot expire before the purchase date.")
	for label, value in (("Expected lifespan", lifespan_years), ("Replacement interval", replacement_years)):
		if value is not None and float(value) < 0:
			raise ValueError(f"{label} cannot be negative.")
	if lifespan_years and replacement_years and float(replacement_years) > float(lifespan_years):
		raise ValueError("Replacement interval cannot be longer than the expected lifespan.")


def validate_asset_register(doc, method=None):
	"""Asset hook: equipment code format and lifecycle rules (only when the fields are filled)."""
	import frappe

	code = doc.get("css_equipment_code")
	if code:
		try:
			doc.css_equipment_code = validate_equipment_code(code)
		except ValueError as error:
			frappe.throw(str(error))
		other = frappe.db.exists("Asset", {"css_equipment_code": doc.css_equipment_code, "name": ["!=", doc.name or ""]})
		if other:
			frappe.throw(f"Equipment code {doc.css_equipment_code} is already used by {other}.")
	try:
		validate_lifecycle(
			doc.get("css_warranty_expiry"), doc.get("purchase_date"),
			doc.get("css_expected_lifespan_years"), doc.get("css_replacement_interval_years"),
		)
	except ValueError as error:
		frappe.throw(str(error))
