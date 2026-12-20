import frappe
from frappe import _
from frappe.model.document import Document

from css_group_core.spare_parts import watch_status


class CSSSparePartWatch(Document):
	def validate(self):
		filters = {"item_code": self.item_code}
		if self.warehouse:
			filters["warehouse"] = self.warehouse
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
	rows = []
	for name in names:
		doc = frappe.get_doc("CSS Spare Part Watch", name)
		doc.save()  # refresh stock and shortage
		if doc.shortage_qty > 0:
			rows.append(doc)
	if not rows:
		frappe.throw(_("None of the selected spare parts is short."))
	request = frappe.new_doc("Material Request")
	request.material_request_type = "Purchase"
	request.company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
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
