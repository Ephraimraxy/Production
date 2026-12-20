from collections import defaultdict
from decimal import Decimal
from hashlib import sha256

from css_group_core.tolerance import is_within_tolerance


ZERO = Decimal("0")
OUTPUT_CATEGORIES = ("Good", "Damaged", "Recoverable By-product", "Waste", "WIP")
MATERIAL_MOVEMENTS = (
	"Transfer",
	"Transfer Return",
	"Consumption",
	"Consumption Return",
)


def _quantity(value):
	quantity = Decimal(str(value if value is not None else 0))
	if not quantity.is_finite() or quantity < ZERO:
		raise ValueError("Manufacturing quantities must be finite and non-negative.")
	return quantity


def _signed_quantity(value):
	quantity = Decimal(str(value if value is not None else 0))
	if not quantity.is_finite():
		raise ValueError("Manufacturing variances must be finite.")
	return quantity


def _material_exception_key(prefix, item_code, stock_uom):
	identity = f"{item_code}\0{stock_uom}".encode()
	return f"{prefix}:{sha256(identity).hexdigest()[:24]}"


def reconcile_materials(expected_rows, actual_rows):
	materials = {}
	for row in expected_rows:
		key = (row["item_code"], row["stock_uom"])
		material = materials.setdefault(
			key,
			{
				"expected_qty": ZERO,
				"transferred_qty": ZERO,
				"transfer_return_qty": ZERO,
				"consumed_qty": ZERO,
				"consumption_return_qty": ZERO,
			},
		)
		material["expected_qty"] += _quantity(row["expected_qty"])

	for row in actual_rows:
		movement = row["movement_type"]
		if movement not in MATERIAL_MOVEMENTS:
			raise ValueError(f"Unknown material movement type: {movement}")
		key = (row["item_code"], row["stock_uom"])
		material = materials.setdefault(
			key,
			{
				"expected_qty": ZERO,
				"transferred_qty": ZERO,
				"transfer_return_qty": ZERO,
				"consumed_qty": ZERO,
				"consumption_return_qty": ZERO,
			},
		)
		field = {
			"Transfer": "transferred_qty",
			"Transfer Return": "transfer_return_qty",
			"Consumption": "consumed_qty",
			"Consumption Return": "consumption_return_qty",
		}[movement]
		material[field] += _quantity(row["qty"])

	result = []
	for (item_code, stock_uom), values in sorted(materials.items()):
		transferred = values["transferred_qty"] - values["transfer_return_qty"]
		consumed = values["consumed_qty"] - values["consumption_return_qty"]
		expected = values["expected_qty"]
		result.append(
			{
				"item_code": item_code,
				"stock_uom": stock_uom,
				"expected_qty": float(expected),
				"transferred_qty": float(values["transferred_qty"]),
				"transfer_return_qty": float(values["transfer_return_qty"]),
				"net_transferred_qty": float(transferred),
				"consumed_qty": float(values["consumed_qty"]),
				"consumption_return_qty": float(values["consumption_return_qty"]),
				"net_consumed_qty": float(consumed),
				"wip_balance_qty": float(transferred - consumed),
				"transfer_variance_qty": float(transferred - expected),
				"usage_variance_qty": float(consumed - expected),
			}
		)
	return result


def calculate_theoretical_output(bom_requirements, actual_material_rows):
	requirements = {}
	for row in bom_requirements:
		key = (row["item_code"], row["stock_uom"])
		required = _quantity(row["required_per_unit"])
		if required == ZERO:
			raise ValueError("BOM material requirement per unit must be greater than zero.")
		requirements[key] = requirements.get(key, ZERO) + required

	if not requirements:
		raise ValueError("At least one stock BOM material is required to calculate theoretical output.")

	actual = defaultdict(Decimal)
	for row in actual_material_rows:
		key = (row["item_code"], row["stock_uom"])
		actual[key] += _signed_quantity(row["net_consumed_qty"])
	output_limits = [
		max(actual.get(key, ZERO), ZERO) / required for key, required in requirements.items()
	]
	return float(min(output_limits))


def reconcile_outputs(
	planned_qty,
	production_item,
	finished_uom,
	native_finished_qty,
	output_rows,
	theoretical_output_qty=None,
):
	planned = _quantity(planned_qty)
	theoretical = _quantity(
		planned if theoretical_output_qty is None else theoretical_output_qty
	)
	native_finished = _quantity(native_finished_qty)
	outputs = defaultdict(Decimal)
	traced_main_product_output = ZERO

	for row in output_rows:
		category = row["output_category"]
		if category not in OUTPUT_CATEGORIES:
			raise ValueError(f"Unknown output category: {category}")
		if category in ("Good", "Damaged") and row["item_code"] != production_item:
			raise ValueError("Good and damaged output must use the Work Order finished Item.")
		if category == "Recoverable By-product" and row["item_code"] == production_item:
			raise ValueError("Recoverable by-product must be a distinct Item.")
		key = (row["item_code"], row["stock_uom"], category)
		quantity = _quantity(row["qty"])
		outputs[key] += quantity
		if (
			row["item_code"] == production_item
			and row["stock_uom"] == finished_uom
			and category != "Recoverable By-product"
			and row.get("is_stock_traced", True)
		):
			traced_main_product_output += quantity

	accounted_output = sum(
		(
			quantity
			for (_item_code, stock_uom, _category), quantity in outputs.items()
			if stock_uom == finished_uom
		),
		ZERO,
	)
	incompatible_uom_rows = [
		{
			"item_code": item_code,
			"stock_uom": stock_uom,
			"output_category": category,
			"qty": float(quantity),
		}
		for (item_code, stock_uom, category), quantity in sorted(outputs.items())
		if stock_uom != finished_uom
	]
	good_qty = outputs.get((production_item, finished_uom, "Good"), ZERO)
	result_rows = [
		{
			"item_code": item_code,
			"stock_uom": stock_uom,
			"output_category": category,
			"qty": float(quantity),
		}
		for (item_code, stock_uom, category), quantity in sorted(outputs.items())
	]
	return {
		"planned_qty": float(planned),
		"theoretical_output_qty": float(theoretical),
		"good_output_qty": float(good_qty),
		"good_output_variance_qty": float(good_qty - planned),
		"accounted_output_qty": float(accounted_output),
		"unexplained_output_qty": float(theoretical - accounted_output),
		"unexplained_output_percent": (
			float((theoretical - accounted_output) / theoretical * Decimal("100"))
			if theoretical
			else (0.0 if accounted_output == ZERO else None)
		),
		"unclassified_finished_qty": float(max(native_finished - traced_main_product_output, ZERO)),
		"overclassified_finished_qty": float(max(traced_main_product_output - native_finished, ZERO)),
		"incompatible_uom_rows": incompatible_uom_rows,
		"output_rows": result_rows,
	}


def build_reconciliation_exceptions(material_rows, output_summary, tolerance_percent=None):
	exceptions = []
	for row in material_rows:
		transfer_variance = _signed_quantity(row.get("transfer_variance_qty", 0))
		if transfer_variance:
			exceptions.append(
				{
					"exception_key": _material_exception_key(
						"material-transfer-variance", row["item_code"], row["stock_uom"]
					),
					"exception_type": "Material Transfer Variance",
					"variance_qty": float(transfer_variance),
					"stock_uom": row["stock_uom"],
					"details": (
						f"{row['item_code']}: expected {row['expected_qty']} transferred, "
						f"recorded {row['net_transferred_qty']}."
					),
				}
			)
		variance = _signed_quantity(row["usage_variance_qty"])
		if variance:
			exceptions.append(
				{
					"exception_key": _material_exception_key(
						"material-usage", row["item_code"], row["stock_uom"]
					),
					"exception_type": "Material Usage Variance",
					"variance_qty": float(variance),
					"stock_uom": row["stock_uom"],
					"details": (
						f"{row['item_code']}: expected {row['expected_qty']}, "
						f"net consumed {row['net_consumed_qty']}."
					),
				}
			)
		for field, exception_type, key_prefix in (
			("net_transferred_qty", "Transfer Return Exceeds Transfer", "transfer-return"),
			("net_consumed_qty", "Consumption Return Exceeds Consumption", "consumption-return"),
		):
			net_qty = _signed_quantity(row.get(field, 0))
			if net_qty < ZERO:
				exceptions.append(
					{
						"exception_key": _material_exception_key(
							key_prefix, row["item_code"], row["stock_uom"]
						),
						"exception_type": exception_type,
						"variance_qty": float(net_qty),
						"stock_uom": row["stock_uom"],
						"details": f"{row['item_code']}: recorded return exceeds the corresponding issue.",
					}
				)
		wip_balance = _signed_quantity(row["wip_balance_qty"])
		if wip_balance < ZERO:
			exceptions.append(
				{
					"exception_key": _material_exception_key(
						"negative-wip", row["item_code"], row["stock_uom"]
					),
					"exception_type": "Negative WIP Balance",
					"variance_qty": float(wip_balance),
					"stock_uom": row["stock_uom"],
					"details": (
						f"{row['item_code']}: net consumed exceeds net material transferred to WIP."
					),
				}
			)

	for field, exception_type, key in (
		("good_output_variance_qty", "Good Output Variance", "good-output-variance"),
		("unexplained_output_qty", "Unexplained Output Balance", "unexplained-output"),
		("unclassified_finished_qty", "Unclassified Finished Output", "unclassified-finished"),
		("overclassified_finished_qty", "Overclassified Finished Output", "overclassified-finished"),
	):
		variance = _signed_quantity(output_summary[field])
		if variance:
			details = f"Measured variance: {variance}. No tolerance has been applied."
			if field == "unexplained_output_qty" and tolerance_percent is not None:
				percent = output_summary.get("unexplained_output_percent")
				if is_within_tolerance(percent, tolerance_percent):
					continue
				shown = "undefined" if percent is None else f"{abs(Decimal(str(percent))):.2f}%"
				details = (
					f"Measured variance: {variance} ({shown} of theoretical output), above the approved "
					f"tolerance of {Decimal(str(tolerance_percent)):.2f}%."
				)
			exceptions.append(
				{
					"exception_key": key,
					"exception_type": exception_type,
					"variance_qty": float(variance),
					"stock_uom": output_summary.get("finished_uom"),
					"details": details,
				}
			)

	for row in output_summary.get("incompatible_uom_rows", []):
		exceptions.append(
			{
				"exception_key": _material_exception_key(
					f"output-uom:{row['output_category']}",
					row["item_code"],
					row["stock_uom"],
				),
				"exception_type": "Output UOM Requires Approved Conversion",
				"variance_qty": row["qty"],
				"stock_uom": row["stock_uom"],
				"details": (
					f"{row['item_code']} {row['output_category']} quantity cannot be added to "
					f"theoretical output in {output_summary['finished_uom']} without an approved conversion."
				),
			}
		)

	return exceptions
