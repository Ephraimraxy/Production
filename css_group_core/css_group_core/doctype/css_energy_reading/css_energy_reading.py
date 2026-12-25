import math

import frappe
from frappe import _
from frappe.model.document import Document

from css_group_core.operational_controls import calculate_energy_cost


class CSSEnergyReading(Document):
	def validate(self):
		for label, value in (
			("Grid kWh", self.grid_kwh), ("Generator kWh", self.generator_kwh),
			("Diesel litres", self.generator_litres), ("Operating hours", self.operating_hours),
			("Good output", self.good_output_qty),
		):
			if value is not None and not math.isfinite(float(value)):
				frappe.throw(_("{0} must be a normal number.").format(label))
			if value is not None and float(value) < 0:
				frappe.throw(_("{0} cannot be negative.").format(label))
		total_kwh = float(self.grid_kwh or 0) + float(self.generator_kwh or 0)
		if total_kwh <= 0 and not float(self.generator_litres or 0):
			frappe.throw(_("Enter grid kWh, generator kWh or diesel litres."))
		grid_cost = float(self.grid_kwh or 0) * float(self.grid_tariff_per_kwh or 0)
		diesel_cost = float(self.generator_litres or 0) * float(self.diesel_price_per_litre or 0)
		result = calculate_energy_cost(total_kwh, 1, self.good_output_qty or 0, self.operating_hours or 0)
		self.total_kwh = total_kwh
		self.total_energy_cost = grid_cost + diesel_cost
		self.kwh_per_output_unit = result["kwh_per_output_unit"]
		self.cost_per_output_unit = (
			self.total_energy_cost / float(self.good_output_qty) if self.good_output_qty else 0
		)
