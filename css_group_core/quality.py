import frappe
from frappe import _
from frappe.utils import getdate, now_datetime

from css_group_core.organizational_unit_types import is_root_unit_type

INSPECTION_TYPES = {
	"Incoming": "Incoming",
	"In Process": "In Process",
	"Finished Product": "Outgoing",
}


def get_all_permitted_rows(doctype, filters, fields):
	rows = []
	start = 0
	page_length = 1000

	while True:
		page = frappe.get_list(
			doctype,
			filters=filters,
			fields=fields,
			start=start,
			page_length=page_length,
			order_by="name asc",
		)
		rows.extend(page)
		if len(page) < page_length:
			return rows
		start += page_length


def get_active_quality_specification(item_code, inspection_type, company, unit, at_date):
	candidates = get_all_permitted_rows(
		"CSS Quality Specification",
		{
			"item_code": item_code,
			"company": company,
			"docstatus": 1,
			"valid_from": ["<=", at_date],
			"valid_to": [">=", at_date],
		},
		["name", "css_organizational_unit"],
	)
	matching = []
	has_stage_for_item = False

	for candidate in candidates:
		specification = frappe.get_doc("CSS Quality Specification", candidate.name)
		specification.check_permission("read")
		stage = next(
			(
				row
				for row in specification.inspection_stages
				if row.inspection_type == inspection_type and row.is_required
			),
			None,
		)
		if not stage:
			continue

		has_stage_for_item = True
		if candidate.css_organizational_unit == unit:
			matching.append((specification, stage))

	if len(matching) > 1:
		frappe.throw(
			_("More than one active Quality Specification matches {0} for this Item and date.").format(
				inspection_type
			)
		)
	if matching:
		return matching[0]
	if has_stage_for_item:
		frappe.throw(
			_("The active Quality Specification for Item {0} does not match this organizational unit.").format(
				item_code
			)
		)

	return None


def validate_quality_inspection(doc, method=None):
	inspection_type = next(
		(
			css_type
			for css_type, erpnext_type in INSPECTION_TYPES.items()
			if erpnext_type == doc.inspection_type
		),
		None,
	)
	if not inspection_type:
		return

	active = get_active_quality_specification(
		doc.item_code,
		inspection_type,
		doc.company,
		doc.css_organizational_unit,
		doc.report_date,
	)
	if not active:
		if doc.css_quality_specification:
			frappe.throw(
				_("The linked Quality Specification is not active for this Item, stage, date, and unit.")
			)
		return

	specification, stage = active
	if doc.css_quality_specification != specification.name:
		frappe.throw(
			_("Select the active Quality Specification {0}.").format(specification.name)
		)
	if doc.quality_inspection_template != stage.quality_inspection_template:
		frappe.throw(
			_("Use the approved ERPNext Quality Inspection Template for this inspection stage.")
		)
	if not doc.css_inspection_evidence:
		frappe.throw(_("Attach evidence for this controlled Quality Inspection."))

	allowed_references = {
		"Incoming": {"Purchase Receipt"},
		"In Process": {"Job Card", "Stock Entry"},
		"Finished Product": {"Stock Entry", "Delivery Note"},
	}
	if doc.reference_type not in allowed_references[inspection_type]:
		frappe.throw(
			_("The reference document type does not match the configured inspection stage.")
		)

	item = frappe.get_doc("Item", doc.item_code)
	item.check_permission("read")
	validate_quality_inspection_source(doc, item.has_batch_no)
	if item.has_batch_no:
		if not doc.batch_no:
			frappe.throw(_("A batch-tracked Item requires a Batch on its Quality Inspection."))
		batch = frappe.get_doc("Batch", doc.batch_no)
		batch.check_permission("read")
		if batch.item != doc.item_code:
			frappe.throw(_("The Quality Inspection Batch must belong to the inspected Item."))


def latest_batch_disposition(batch_no, inspection_type, company, unit, at_date):
	records = frappe.get_list(
		"CSS Quality Batch Disposition",
		filters={
			"batch_no": batch_no,
			"inspection_type": inspection_type,
			"company": company,
			"css_organizational_unit": unit,
			"docstatus": 1,
			"disposition_date": ["<=", at_date],
		},
		fields=["name", "disposition"],
		order_by="disposition_date desc, creation desc",
		page_length=1,
	)
	return records[0] if records else None


def _batch_numbers_from_row(row):
	batch_numbers = set()
	if row.get("batch_no"):
		batch_numbers.add(row.batch_no)

	bundle_name = row.get("serial_and_batch_bundle")
	if bundle_name:
		bundle = frappe.get_doc("Serial and Batch Bundle", bundle_name)
		bundle.check_permission("read")
		batch_numbers.update(entry.batch_no for entry in bundle.entries if entry.batch_no)

	return batch_numbers


def validate_quality_inspection_source(doc, item_has_batch_no=False):
	source = frappe.get_doc(doc.reference_type, doc.reference_name)
	source.check_permission("read")
	if not source.get("company") or source.get("company") != doc.company:
		frappe.throw(_("The Quality Inspection Company must match its source document."))

	if doc.reference_type == "Job Card":
		if source.production_item != doc.item_code:
			frappe.throw(_("The Job Card production Item must match the Quality Inspection Item."))
		if item_has_batch_no and source.get("batch_no") != doc.batch_no:
			frappe.throw(_("The Job Card Batch must match the Quality Inspection Batch."))
		if source.get("css_organizational_unit") != doc.css_organizational_unit:
			frappe.throw(_("The Quality Inspection unit must match its Job Card."))
		return

	rows = [row for row in (source.get("items") or []) if row.item_code == doc.item_code]
	if doc.get("child_row_reference"):
		rows = [row for row in rows if row.name == doc.child_row_reference]
	if item_has_batch_no and doc.batch_no:
		rows = [row for row in rows if doc.batch_no in _batch_numbers_from_row(row)]
	if not rows:
		frappe.throw(
			_("The source document must contain the inspected Item and Batch on the referenced row.")
		)

	if doc.reference_type == "Delivery Note":
		units = {
			frappe.db.get_value("Warehouse", row.warehouse, "css_organizational_unit")
			for row in rows
			if row.get("warehouse")
		}
		if doc.css_organizational_unit not in units:
			frappe.throw(_("The Quality Inspection unit must match the Delivery Note warehouse."))
	elif source.get("css_organizational_unit") != doc.css_organizational_unit:
		frappe.throw(_("The Quality Inspection unit must match its source document."))


def _require_batch_release(item_code, batch_no, inspection_type, company, unit, at_date):
	active = get_active_quality_specification(
		item_code, inspection_type, company, unit, at_date
	)
	if not active:
		return
	specification, stage = active
	if not stage.is_required:
		return

	disposition = latest_batch_disposition(
		batch_no, inspection_type, company, unit, at_date
	)
	if not disposition or disposition.disposition != "Release":
		frappe.throw(
			_(
				"Batch {0} has no submitted Release disposition for its active {1} Quality Specification."
			).format(batch_no, inspection_type)
		)


def validate_stock_entry_quality_release(doc, method=None):
	posting_date = doc.posting_date or getdate()
	purpose = doc.purpose
	for row in doc.items:
		batch_numbers = _batch_numbers_from_row(row)
		if not batch_numbers:
			continue

		inspection_types = set()
		if purpose in ("Material Receipt", "Purchase", "Subcontracting Receipt", "Repack"):
			if row.t_warehouse:
				inspection_types.add("Incoming")
		elif purpose == "Manufacture":
			if row.t_warehouse and row.is_finished_item:
				inspection_types.add("Finished Product")
			elif row.t_warehouse:
				inspection_types.add("Incoming")
		elif purpose in (
			"Material Transfer for Manufacture",
			"Material Consumption for Manufacture",
			"Send to Subcontractor",
		):
			if row.s_warehouse:
				inspection_types.add("Incoming")
		elif purpose in ("Return", "Sales Return", "Purchase Return"):
			if row.t_warehouse:
				inspection_types.add("Incoming")
				if row.is_finished_item:
					inspection_types.add("Finished Product")

		for batch_no in batch_numbers:
			for inspection_type in sorted(inspection_types):
				_require_batch_release(
					row.item_code,
					batch_no,
					inspection_type,
					doc.company,
					doc.css_organizational_unit,
					posting_date,
				)


def validate_purchase_receipt_quality_release(doc, method=None):
	posting_date = doc.posting_date or getdate()
	for row in doc.items:
		batch_numbers = _batch_numbers_from_row(row)
		if not batch_numbers:
			continue
		for batch_no in batch_numbers:
			_require_batch_release(
				row.item_code,
				batch_no,
				"Incoming",
				doc.company,
				doc.css_organizational_unit,
				posting_date,
			)


def validate_delivery_note_quality_release(doc, method=None):
	posting_date = doc.posting_date or getdate()
	for row in doc.items:
		for batch_no in _batch_numbers_from_row(row):
			unit = doc.get("css_organizational_unit")
			if not unit and row.get("warehouse"):
				unit = frappe.db.get_value(
					"Warehouse", row.warehouse, "css_organizational_unit"
				)
			_require_batch_release(
				row.item_code,
				batch_no,
				"Finished Product",
				doc.company,
				unit,
				posting_date,
			)


def validate_quality_inspection_cancellation(doc, method=None):
	disposition = frappe.db.exists(
		"CSS Quality Batch Disposition",
		{"quality_inspection": doc.name, "docstatus": 1},
	)
	monitoring = frappe.db.exists(
		"CSS Food Safety Monitoring",
		{"quality_inspection": doc.name, "docstatus": 1},
	)
	if disposition or monitoring:
		frappe.throw(
			_(
				"This inspection supports a submitted Batch Disposition or Food Safety Monitoring record and cannot be cancelled."
			)
		)


class CSSQualitySpecificationMixin:
	def validate_quality_specification(self):
		self.validate_effective_period()
		self.validate_stages()
		self.validate_item_configuration()
		self.validate_company_unit()
		self.validate_no_overlap()
		self.validate_submitted_immutability()
		self.set_status()

	def validate_effective_period(self):
		if getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("Valid To cannot be before Valid From."))

	def validate_stages(self):
		if not self.inspection_stages or not any(row.is_required for row in self.inspection_stages):
			frappe.throw(_("Add at least one required inspection stage."))

		seen = set()
		for row in self.inspection_stages:
			if row.inspection_type in seen:
				frappe.throw(_("Each inspection stage can appear only once in a Quality Specification."))
			seen.add(row.inspection_type)

			template = frappe.get_doc(
				"Quality Inspection Template", row.quality_inspection_template
			)
			template.check_permission("read")
			if not template.item_quality_inspection_parameter:
				frappe.throw(
					_("Quality Inspection Template {0} has no inspection parameters.").format(
						template.name
					)
				)

	def validate_item_configuration(self):
		item = frappe.get_doc("Item", self.item_code)
		item.check_permission("read")
		if item.disabled:
			frappe.throw(_("A disabled Item cannot have an active Quality Specification."))

		for row in self.inspection_stages:
			if not row.is_required:
				continue
			if row.inspection_type == "Incoming" and not item.inspection_required_before_purchase:
				frappe.throw(
					_(
						"Enable Inspection Required before Purchase on Item {0} to use an Incoming specification."
					).format(item.name)
				)
			if (
				row.inspection_type == "Finished Product"
				and not item.inspection_required_before_delivery
			):
				frappe.throw(
					_(
						"Enable Inspection Required before Delivery on Item {0} to use a Finished Product specification."
					).format(item.name)
				)

	def validate_company_unit(self):
		unit = frappe.db.get_value(
			"CSS Organizational Unit",
			self.css_organizational_unit,
			["company", "unit_type", "is_active"],
			as_dict=True,
		)
		if not unit or is_root_unit_type(unit.unit_type) or not unit.company or not unit.is_active:
			frappe.throw(_("Select an active, company-linked production unit."))
		if unit.company != self.company:
			frappe.throw(_("The specification Company must match its organizational unit."))

	def validate_no_overlap(self):
		specifications = get_all_permitted_rows(
			"CSS Quality Specification",
			{
				"item_code": self.item_code,
				"company": self.company,
				"css_organizational_unit": self.css_organizational_unit,
				"docstatus": 1,
			},
			["name", "valid_from", "valid_to"],
		)
		for specification in specifications:
			if specification.name == self.name:
				continue
			if getdate(specification.valid_from) <= getdate(self.valid_to) and getdate(
				specification.valid_to
			) >= getdate(self.valid_from):
				frappe.throw(
					_("Quality Specification {0} overlaps this effective period.").format(
						specification.name
					)
				)

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"specification_code",
			"item_code",
			"company",
			"css_organizational_unit",
			"valid_from",
			"valid_to",
			"source_evidence",
			"approval_decision",
			"approved_by",
			"approved_on",
			"inspection_stages",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(_("A submitted Quality Specification is immutable; amend it instead."))

	def before_submit_quality_specification(self):
		if not self.source_evidence:
			frappe.throw(_("Attach the approved product specification or inspection procedure."))
		if not (self.approval_decision or "").strip():
			frappe.throw(_("Record the Quality Specification approval decision."))
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()

	def set_status(self):
		self.status = {0: "Draft", 1: "Approved", 2: "Cancelled"}.get(
			self.docstatus, "Draft"
		)

	def before_cancel_quality_specification(self):
		inspection = frappe.db.exists(
			"Quality Inspection",
			{"css_quality_specification": self.name, "docstatus": ["<", 2]},
		)
		disposition = frappe.db.exists(
			"CSS Quality Batch Disposition",
			{"quality_specification": self.name, "docstatus": ["<", 2]},
		)
		if inspection or disposition:
			frappe.throw(
				_("Cancel linked Quality Inspections and Batch Dispositions before this specification.")
			)

	def on_submit_quality_specification(self):
		self.db_set("status", "Approved")

	def on_cancel_quality_specification(self):
		self.db_set("status", "Cancelled")


class CSSQualityBatchDispositionMixin:
	def validate_quality_batch_disposition(self):
		self.validate_batch_and_specification()
		self.validate_inspection()
		self.validate_disposition_chain()
		self.validate_submitted_immutability()
		self.set_status()

	def validate_batch_and_specification(self):
		batch = frappe.get_doc("Batch", self.batch_no)
		batch.check_permission("read")
		if batch.item != self.item_code:
			frappe.throw(_("The Batch must belong to the selected Item."))

		active = get_active_quality_specification(
			self.item_code,
			self.inspection_type,
			self.company,
			self.css_organizational_unit,
			self.disposition_date,
		)
		if not active:
			frappe.throw(_("No submitted, effective Quality Specification applies to this Batch."))
		specification, stage = active
		if specification.name != self.quality_specification:
			frappe.throw(_("Select the active Quality Specification for this Batch and stage."))
		if not stage.is_required:
			frappe.throw(_("This inspection stage is not configured as required."))

	def validate_inspection(self):
		inspection = frappe.get_doc("Quality Inspection", self.quality_inspection)
		inspection.check_permission("read")
		if inspection.docstatus != 1:
			frappe.throw(_("Only a submitted Quality Inspection can support a Batch Disposition."))
		if inspection.inspection_type != INSPECTION_TYPES[self.inspection_type]:
			frappe.throw(_("The Quality Inspection stage does not match the Batch Disposition stage."))
		if (
			inspection.item_code != self.item_code
			or inspection.batch_no != self.batch_no
			or inspection.css_quality_specification != self.quality_specification
		):
			frappe.throw(
				_("The Quality Inspection must match the Batch, Item, and Quality Specification.")
			)

		if self.disposition == "Release" and inspection.status != "Accepted":
			frappe.throw(_("A Batch can be released only after an Accepted Quality Inspection."))
		if self.disposition == "Reject" and inspection.status != "Rejected":
			frappe.throw(_("A Batch can be rejected only after a Rejected Quality Inspection."))

		if self.disposition == "Release":
			open_action = frappe.get_list(
				"Quality Action",
				filters={"css_quality_inspection": inspection.name, "status": "Open"},
				fields=["name"],
				page_length=1,
			)
			if open_action:
				frappe.throw(
					_("Resolve the open Quality Action {0} before releasing this Batch.").format(
						open_action[0].name
					)
				)
			self.validate_food_safety_deviations()

	def validate_food_safety_deviations(self):
		deviations = get_all_permitted_rows(
			"CSS Food Safety Monitoring",
			{
				"batch_no": self.batch_no,
				"outcome": "Deviation",
				"docstatus": 1,
			},
			["name", "quality_action"],
		)
		for deviation in deviations:
			if not deviation.quality_action:
				frappe.throw(
					_("Resolve Food Safety Monitoring deviation {0} before releasing this Batch.").format(
						deviation.name
					)
				)
			action = frappe.get_doc("Quality Action", deviation.quality_action)
			action.check_permission("read")
			if action.status != "Completed":
				frappe.throw(
					_("Complete Corrective/Preventive Action {0} before releasing this Batch.").format(
						action.name
					)
				)

	def validate_disposition_chain(self):
		previous = frappe.get_list(
			"CSS Quality Batch Disposition",
			filters={
				"batch_no": self.batch_no,
				"inspection_type": self.inspection_type,
				"docstatus": 1,
			},
			fields=["name", "disposition_date"],
			order_by="disposition_date desc, creation desc",
			page_length=1,
		)
		if previous:
			if self.supersedes != previous[0].name:
				frappe.throw(
					_("Link the latest Batch Disposition in Supersedes to preserve the decision history.")
				)
			if getdate(self.disposition_date) < getdate(previous[0].disposition_date):
				frappe.throw(_("A new Batch Disposition cannot predate the decision it supersedes."))
		elif self.supersedes:
			frappe.throw(_("Supersedes must be blank for the first Batch Disposition."))

	def before_submit_quality_batch_disposition(self):
		if not self.source_evidence:
			frappe.throw(_("Attach evidence for the Batch Disposition."))
		if not (self.decision_notes or "").strip():
			frappe.throw(_("Record the Batch Disposition decision and rationale."))
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()

	def validate_submitted_immutability(self):
		before = self.get_doc_before_save()
		if not before or before.docstatus != 1:
			return
		fields = (
			"batch_no",
			"item_code",
			"inspection_type",
			"company",
			"css_organizational_unit",
			"quality_specification",
			"quality_inspection",
			"disposition",
			"disposition_date",
			"supersedes",
			"source_evidence",
			"decision_notes",
			"approved_by",
			"approved_on",
		)
		if any(before.get(field) != self.get(field) for field in fields):
			frappe.throw(_("A submitted Batch Disposition is immutable; create a superseding decision."))

	def before_cancel_quality_batch_disposition(self):
		later = frappe.get_list(
			"CSS Quality Batch Disposition",
			filters={
				"batch_no": self.batch_no,
				"inspection_type": self.inspection_type,
				"docstatus": 1,
				"supersedes": self.name,
			},
			fields=["name"],
			page_length=1,
		)
		if later:
			frappe.throw(_("A Batch Disposition with a later decision must be cancelled first."))

		movement = frappe.db.sql(
			"""
			SELECT sle.name
			FROM `tabStock Ledger Entry` sle
			LEFT JOIN `tabSerial and Batch Entry` batch_entry
				ON batch_entry.parent = sle.serial_and_batch_bundle
			WHERE (sle.batch_no = %s OR batch_entry.batch_no = %s)
				AND sle.creation >= %s
			LIMIT 1
			""",
			(self.batch_no, self.batch_no, self.approved_on),
		)
		if movement:
			frappe.throw(
				_("This Batch has stock movements after the disposition; create a superseding decision.")
			)

	def set_status(self):
		self.status = {0: "Draft", 1: "Approved", 2: "Cancelled"}.get(
			self.docstatus, "Draft"
		)
