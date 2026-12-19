import frappe
from frappe import _

MANUFACTURING_PURPOSES = {
	"Material Transfer for Manufacture",
	"Material Consumption for Manufacture",
	"Manufacture",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	batch = get_scoped_batch(filters.batch_no, filters.company, filters.css_organizational_unit)
	rows = build_backward_trace(
		batch,
		lambda batch_no: find_producer_runs(
			batch_no, filters.company, filters.css_organizational_unit
		),
		lambda run_name: load_production_run(
			run_name, filters.company, filters.css_organizational_unit
		),
		get_verified_batch_source,
	)
	return get_columns(), rows


def validate_filters(filters):
	if not all(filters.get(field) for field in ("company", "css_organizational_unit", "batch_no")):
		frappe.throw(_("Company, CSS Organizational Unit, and Batch are required."))

	unit = frappe.get_list(
		"CSS Organizational Unit",
		filters={"name": filters.css_organizational_unit, "company": filters.company},
		fields=["name"],
		page_length=1,
	)
	if not unit:
		frappe.throw(_("The selected organizational unit is unavailable or outside your access."))


def get_scoped_batch(batch_no, company, unit):
	batch = frappe.get_doc("Batch", batch_no)
	batch.check_permission("read")
	unit_company = frappe.db.get_value("CSS Organizational Unit", unit, "company")
	if batch.css_organizational_unit != unit or unit_company != company:
		frappe.throw(_("The Batch must belong to the selected Company and organizational unit."))

	return frappe._dict({"name": batch.name, "item_code": batch.item})


def find_producer_runs(batch_no, company, unit):
	return frappe.db.sql(
		"""
		SELECT DISTINCT run.name
		FROM `tabCSS Manufacturing Run` run
		INNER JOIN `tabCSS Manufacturing Run Output` output
			ON output.parent = run.name
		LEFT JOIN `tabSerial and Batch Entry` batch_entry
			ON batch_entry.parent = output.serial_and_batch_bundle
			AND batch_entry.is_cancelled = 0
		WHERE run.docstatus = 1
			AND run.company = %s
			AND run.css_organizational_unit = %s
			AND output.source_type = 'Stock Entry Detail'
			AND (output.batch_no = %s OR batch_entry.batch_no = %s)
		ORDER BY run.name
		""",
		(company, unit, batch_no, batch_no),
		pluck=True,
	)


def load_production_run(run_name, company, unit):
	run = frappe.get_doc("CSS Manufacturing Run", run_name)
	run.check_permission("read")
	if run.docstatus != 1 or run.company != company or run.css_organizational_unit != unit:
		frappe.throw(_("The linked Manufacturing Run is not available in the selected scope."))

	entries = {}
	for source in run.stock_entries:
		entry = frappe.get_doc("Stock Entry", source.stock_entry)
		entry.check_permission("read")
		if (
			entry.docstatus != 1
			or entry.company != company
			or entry.css_organizational_unit != unit
			or entry.work_order != run.work_order
			or entry.purpose not in MANUFACTURING_PURPOSES
		):
			frappe.throw(_("A linked Stock Entry does not match the Manufacturing Run scope."))
		entries[entry.name] = entry

	details_by_name = {
		(detail.name): (entry, detail)
		for entry in entries.values()
		for detail in entry.items
	}
	outputs = []
	for row in run.output_rows:
		if row.source_type != "Stock Entry Detail":
			continue
		source = details_by_name.get(row.stock_entry_detail)
		if not source or source[0].name != row.stock_entry:
			frappe.throw(_("A Manufacturing Run output references a missing Stock Entry row."))
		entry, detail = source
		if entry.purpose != "Manufacture" or not detail.t_warehouse:
			frappe.throw(_("A traced Manufacturing Run output must reference a Manufacture receipt row."))
		if detail.item_code != row.item_code:
			frappe.throw(_("The Manufacturing Run output Item differs from its Stock Entry row."))
		for batch_no in get_row_batch_numbers(detail, entry):
			batch = get_scoped_batch(batch_no, company, unit)
			if batch.item_code != detail.item_code:
				frappe.throw(_("A produced Batch does not belong to its Stock Entry Item."))
			outputs.append(
				frappe._dict(
					{
						"batch_no": batch_no,
						"item_code": detail.item_code,
						"stock_entry": entry.name,
					}
				)
			)

	inputs = {}
	for entry in entries.values():
		if entry.is_return:
			continue
		for detail in entry.items:
			if not detail.s_warehouse:
				continue
			item = frappe.get_cached_doc("Item", detail.item_code)
			if not item.has_batch_no:
				continue
			batch_numbers = get_row_batch_numbers(detail, entry)
			if not batch_numbers:
				frappe.throw(
					_("Batch-tracked input {0} in Stock Entry {1} has no batch reference.").format(
						detail.item_code, entry.name
					)
				)
			for batch_no in batch_numbers:
				batch = get_scoped_batch(batch_no, company, unit)
				if batch.item_code != detail.item_code:
					frappe.throw(_("An input Batch does not belong to its Stock Entry Item."))
				inputs.setdefault(
					batch_no,
					frappe._dict(
						{
							"name": batch_no,
							"item_code": detail.item_code,
							"stock_entry": entry.name,
						}
					),
				)

	return frappe._dict(
		{
			"name": run.name,
			"work_order": run.work_order,
			"outputs": outputs,
			"inputs": list(inputs.values()),
		}
	)


def get_row_batch_numbers(row, source_doc):
	batch_numbers = {row.batch_no} if row.get("batch_no") else set()
	bundle_name = row.get("serial_and_batch_bundle")
	if not bundle_name:
		return sorted(batch_numbers)

	bundle = frappe.get_doc("Serial and Batch Bundle", bundle_name)
	if (
		bundle.is_cancelled
		or bundle.item_code != row.item_code
		or bundle.voucher_type != source_doc.doctype
		or bundle.voucher_no != source_doc.name
	):
		frappe.throw(_("The Serial and Batch Bundle does not match its authorized source document."))

	batch_numbers.update(
		entry.batch_no
		for entry in bundle.entries
		if entry.batch_no and not entry.is_cancelled
	)
	return sorted(batch_numbers)


def get_verified_batch_source(batch):
	batch_doc = frappe.get_doc("Batch", batch.name)
	batch_doc.check_permission("read")
	if batch_doc.item != batch.item_code:
		frappe.throw(_("The Batch Item changed while its genealogy was being read."))

	source_type = batch_doc.reference_doctype
	source_name = batch_doc.reference_name
	if source_type not in ("Purchase Receipt", "Stock Entry") or not source_name:
		return None

	source = frappe.get_doc(source_type, source_name)
	source.check_permission("read")
	if (
		source.company != frappe.db.get_value(
			"CSS Organizational Unit", batch_doc.css_organizational_unit, "company"
		)
		or source.css_organizational_unit != batch_doc.css_organizational_unit
	):
		frappe.throw(_("The Batch source document does not match its organizational scope."))

	source_rows = [
		row for row in source.items if row.item_code == batch_doc.item and batch.name in get_row_batch_numbers(row, source)
	]
	if not source_rows:
		frappe.throw(_("The Batch is not present on its linked source document."))

	supplier = source.supplier if source_type == "Purchase Receipt" else None
	return frappe._dict(
		{
			"source_doctype": source_type,
			"source_document": source.name,
			"supplier": supplier,
		}
	)


def build_backward_trace(start_batch, find_producers, load_run, get_source):
	rows = [build_row("Requested Batch", start_batch, 0)]
	pending = [(start_batch, 0)]
	visited_batches = set()

	while pending:
		batch, depth = pending.pop()
		if batch.name in visited_batches:
			continue
		visited_batches.add(batch.name)

		run_names = find_producers(batch.name)
		if not run_names:
			source = get_source(batch)
			if source:
				rows.append(build_row("Supplier / Source", batch, depth, **source))
			else:
				rows.append(build_row("No linked production or purchase source", batch, depth))
			continue

		for run_name in run_names:
			run = load_run(run_name)
			produced = [row for row in run.outputs if row.batch_no == batch.name]
			if not produced:
				frappe.throw(_("A candidate Manufacturing Run does not contain the requested output Batch."))
			for output in produced:
				rows.append(
					build_row(
						"Produced by Manufacturing Run",
						batch,
						depth,
						manufacturing_run=run.name,
						work_order=run.work_order,
						stock_entry=output.stock_entry,
					)
				)
			for input_batch in run.inputs:
				rows.append(
					build_row(
						"Consumed input",
						input_batch,
						depth + 1,
						manufacturing_run=run.name,
						work_order=run.work_order,
						stock_entry=input_batch.stock_entry,
					)
				)
				pending.append((input_batch, depth + 1))

	return rows


def build_row(relationship, batch, depth, **details):
	row = {
		"depth": depth,
		"relationship": _(relationship),
		"batch_no": batch.name,
		"item_code": batch.item_code,
	}
	row.update(details)
	return row


def get_columns():
	return [
		{"label": _("Depth"), "fieldname": "depth", "fieldtype": "Int", "width": 70},
		{"label": _("Relationship"), "fieldname": "relationship", "fieldtype": "Data", "width": 220},
		{"label": _("Batch"), "fieldname": "batch_no", "fieldtype": "Link", "options": "Batch", "width": 150},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 150},
		{
			"label": _("Manufacturing Run"),
			"fieldname": "manufacturing_run",
			"fieldtype": "Link",
			"options": "CSS Manufacturing Run",
			"width": 170,
		},
		{"label": _("Work Order"), "fieldname": "work_order", "fieldtype": "Link", "options": "Work Order", "width": 150},
		{"label": _("Stock Entry"), "fieldname": "stock_entry", "fieldtype": "Link", "options": "Stock Entry", "width": 150},
		{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 150},
		{"label": _("Source Type"), "fieldname": "source_doctype", "fieldtype": "Link", "options": "DocType", "width": 140},
		{
			"label": _("Source Document"),
			"fieldname": "source_document",
			"fieldtype": "Dynamic Link",
			"options": "source_doctype",
			"width": 170,
		},
	]
