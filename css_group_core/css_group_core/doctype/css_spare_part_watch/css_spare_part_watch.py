import frappe
from frappe import _
from frappe.model.document import Document

from css_group_core.spare_parts import watch_status
from css_group_core.warehouse_access import get_warehouse_names_for_unit


class CSSSparePartWatch(Document):
	def validate(self):
		if not self.css_organizational_unit:
			frappe.throw(_("Assign this Spare Part Watch to a CSS Organizational Unit first."))

		warehouse_names = get_warehouse_names_for_unit(self.css_organizational_unit)
		if not warehouse_names:
			frappe.throw(
				_("Assign an active Warehouse to this unit or share one with it before checking stock.")
			)
		if self.warehouse and self.warehouse not in warehouse_names:
			frappe.throw(
				_("The selected Warehouse must be assigned to or shared with this CSS Organizational Unit.")
			)

		filters = {
			"item_code": self.item_code,
			"warehouse": ["in", [self.warehouse] if self.warehouse else warehouse_names],
		}
		bins = frappe.get_all("Bin", filters=filters, fields=["actual_qty"], ignore_permissions=True)
		self.stock_qty = sum(float(row.actual_qty or 0) for row in bins)
		days = None
		if self.next_service_date:
			days = (frappe.utils.getdate(self.next_service_date) - frappe.utils.getdate()).days
		try:
			result = watch_status(self.stock_qty, self.minimum_qty, self.upcoming_need_qty, self.lead_time_days, days)
		except ValueError as error:
			frappe.throw(_(str(error)))
		self.shortage_qty = result["shortage_qty"]
		self.status = result["status"]


@frappe.whitelist()
def make_material_request(names):
	"""Create one DRAFT Material Request for watched parts that are short. A person still submits it."""
	frappe.only_for(("CSS Core Manager", "CSS Maintenance Planner", "System Manager"))
	import json

	names = json.loads(names) if isinstance(names, str) else names
	if not isinstance(names, list) or not names:
		frappe.throw(_("Select one or more spare-part watches."))
	rows = []
	for name in names:
		doc = frappe.get_doc("CSS Spare Part Watch", name)
		doc.save()  # refresh stock and shortage
		if doc.shortage_qty > 0:
			rows.append(doc)
	if not rows:
		frappe.throw(_("None of the selected spare parts is short."))

	unit_names = {doc.css_organizational_unit for doc in rows}
	if len(unit_names) != 1 or not next(iter(unit_names)):
		frappe.throw(
			_("Select short spare-part watches from one assigned CSS Organizational Unit.")
		)
	unit_name = next(iter(unit_names))
	company = frappe.db.get_value("CSS Organizational Unit", unit_name, "company")
	if not company:
		frappe.throw(_("The selected CSS Organizational Unit must be linked to a Company."))

	request = frappe.new_doc("Material Request")
	request.material_request_type = "Purchase"
	request.company = company
	request.css_organizational_unit = unit_name
	request.schedule_date = frappe.utils.add_days(frappe.utils.nowdate(), 7)
	for doc in rows:
		request.append("items", {
			"item_code": doc.item_code,
			"qty": doc.shortage_qty,
			"schedule_date": request.schedule_date,
			"warehouse": doc.warehouse,
		})
	request.insert()
	return request.name
