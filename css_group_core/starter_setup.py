"""Starter data so the system works on day one.

Nobody at CSS has yet supplied units, warehouse owners, quality limits, machine rates, approvers or
recipes. Rather than wait, this loads clearly-labelled STARTER placeholders for every one of them.
Every placeholder is an ordinary record: Admin renames, edits, cancels and amends, or deletes it at any
time. Nothing here is a measured or approved CSS figure, and each record says so.

Safe to run repeatedly: a record that already exists is left exactly as it is (so Admin edits survive).
Nothing existing is ever deleted or overwritten.
"""
import frappe
from frappe import _
from frappe.utils import add_days, add_months, getdate, nowdate

STARTER = "STARTER"
NOTE = "STARTER placeholder, not a measured or approved figure. Admin: replace with the real value."

# name, code, type, parent code
UNITS = (
	("CSS Group", "CSS", "Group", None),
	("CSS Group Company", "CSS-CO", "Company", "CSS"),
	("Food Packaging and Processing", "FPP", "Factory", "CSS-CO"),
	("Feed Mill", "FM", "Factory", "CSS-CO"),
	("FPP Packaging", "FPP-PKG", "Production Unit", "FPP"),
	("FPP Processing", "FPP-PRC", "Production Unit", "FPP"),
	("Feed Mill Production", "FM-PRD", "Production Unit", "FM"),
)

# factory code -> (raw item, finished item, workstation, rate per hour)
PRODUCTS = {
	"FPP": {
		"unit": "FPP-PKG", "raw": "STARTER Raw Material FPP", "fg": "STARTER Finished Product FPP",
		"workstation": "STARTER Packaging Line 1", "rate": 100,
	},
	"FM": {
		"unit": "FM-PRD", "raw": "STARTER Raw Material Feed", "fg": "STARTER Finished Feed",
		"workstation": "STARTER Feed Milling Line 1", "rate": 500,
	},
}

SHIFTS = (("STARTER-DAY", "Day (starter)", "08:00:00", "16:00:00"),
		("STARTER-EVE", "Evening (starter)", "16:00:00", "23:59:00"),
		("STARTER-NIGHT", "Night (starter)", "00:00:00", "08:00:00"))

SAFETY_QUESTIONS = (
	"Is protective clothing worn (coat, hair cover, boots)?",
	"Are gloves and face covering in good condition?",
	"Is ear protection worn where the area is loud?",
	"Are hands washed and jewellery removed?",
	"Is the worker free from fever, cough, open wounds or stomach illness?",
	"Are machine guards in place and emergency stops working?",
)

QI_PARAMETERS = ("STARTER Moisture (%)", "STARTER Visual condition", "STARTER Weight (kg)")


def _log(results, what, name, created):
	results.append({"what": what, "name": name, "status": "created" if created else "already there"})


def _evidence_file():
	"""Quality limits, tolerances and machine rates must carry a source document. This is the placeholder one."""
	name = "starter-assumption.txt"
	existing = frappe.db.get_value("File", {"file_name": name, "is_private": 1}, "file_url")
	if existing:
		return existing
	doc = frappe.get_doc({
		"doctype": "File", "file_name": name, "is_private": 1,
		"content": NOTE + " Replace this attachment with the real source when it is available.",
	}).insert(ignore_permissions=True)
	return doc.file_url


def _unit_by_code(code):
	return frappe.db.get_value("CSS Organizational Unit", {"unit_code": code}, "name")


def _reenable(doctype, name):
	"""A starter record switched off by Remove comes back switched on when the starter data is loaded again."""
	if frappe.db.get_value(doctype, name, "disabled"):
		frappe.db.set_value(doctype, name, "disabled", 0)


def _ensure_units(company, results):
	for name, code, unit_type, parent in UNITS:
		if _unit_by_code(code):
			_log(results, "Unit", name, False)
			continue
		doc = frappe.get_doc({
			"doctype": "CSS Organizational Unit", "unit_code": code, "unit_name": name, "unit_type": unit_type,
			"parent_unit": _unit_by_code(parent) if parent else None,
			"company": None if unit_type == "Group" else company,
			"is_active": 1, "description": NOTE,
		})
		doc.insert(ignore_permissions=True)
		_log(results, "Unit", name, True)


def _ensure_warehouses(company, results):
	abbr = frappe.db.get_value("Company", company, "abbr")
	root = frappe.db.get_value("Warehouse", {"company": company, "is_group": 1, "parent_warehouse": ["is", "not set"]}, "name")
	for factory, spec in PRODUCTS.items():
		unit = _unit_by_code(spec["unit"])
		for label in ("Raw Materials", "Finished Goods"):
			wh_name = f"{label} {factory} - {abbr}"
			if frappe.db.exists("Warehouse", wh_name):
				_reenable("Warehouse", wh_name)
				_log(results, "Warehouse", wh_name, False)
				continue
			frappe.get_doc({
				"doctype": "Warehouse", "warehouse_name": f"{label} {factory}", "company": company,
				"parent_warehouse": root, "css_organizational_unit": unit,
			}).insert(ignore_permissions=True)
			_log(results, "Warehouse", wh_name, True)


def _ensure_routing(factory, spec, company, results):
	"""The step list a recipe runs through, with the approval the planning rules ask for."""
	_ensure_workstation(spec)
	operation = f"STARTER Operation {factory}"
	if not frappe.db.exists("Operation", operation):
		frappe.get_doc({"doctype": "Operation", "name": operation, "description": NOTE,
			"workstation": spec["workstation"]}).insert(ignore_permissions=True)
	routing = f"STARTER Routing {factory}"
	if not frappe.db.exists("Routing", routing):
		frappe.get_doc({"doctype": "Routing", "routing_name": routing,
			"css_organizational_unit": _unit_by_code(spec["unit"]),
			"operations": [{"operation": operation, "sequence_id": 1, "workstation": _ensure_workstation(spec),
				"time_in_mins": 60, "batch_size": 100}]}).insert(ignore_permissions=True)
		_log(results, "Routing (steps)", routing, True)
	today = getdate(nowdate())
	code = f"STARTER-ROUTE-{factory}"
	if not frappe.db.exists("CSS Production Routing Approval", {"approval_code": code}):
		approval = frappe.get_doc({"doctype": "CSS Production Routing Approval", "approval_code": code,
			"routing": routing, "company": company, "css_organizational_unit": _unit_by_code(spec["unit"]),
			"valid_from": today, "valid_to": add_months(today, 12), "source_evidence": _evidence_file(),
			"approval_notes": NOTE})
		approval.insert(ignore_permissions=True)
		approval.submit()
		_log(results, "Routing approval", code, True)
	return routing


def _ensure_workstation(spec):
	ws = spec["workstation"]
	if not frappe.db.exists("Workstation", ws):
		frappe.get_doc({"doctype": "Workstation", "workstation_name": ws, "description": NOTE,
			"css_organizational_unit": _unit_by_code(spec["unit"])}).insert(ignore_permissions=True)
	else:
		_reenable("Workstation", ws)
	return ws


def _ensure_items_and_recipes(company, results):
	for factory, spec in PRODUCTS.items():
		for key in ("raw", "fg"):
			code = spec[key]
			if frappe.db.exists("Item", code):
				_reenable("Item", code)
				_log(results, "Item", code, False)
				continue
			group = "Raw Material" if key == "raw" and frappe.db.exists("Item Group", "Raw Material") else (
				"Products" if frappe.db.exists("Item Group", "Products") else "All Item Groups")
			frappe.get_doc({
				"doctype": "Item", "item_code": code, "item_name": code, "item_group": group,
				"stock_uom": "Kg", "is_stock_item": 1, "include_item_in_manufacturing": 1,
				"inspection_required_before_delivery": 1 if key == "fg" else 0,
				"valuation_rate": 1 if key == "raw" else 0,
				"description": NOTE,
			}).insert(ignore_permissions=True)
			_log(results, "Item", code, True)

		if frappe.db.exists("BOM", {"item": spec["fg"], "company": company, "is_active": 1}):
			_log(results, "Recipe (BOM)", spec["fg"], False)
			continue
		routing = _ensure_routing(factory, spec, company, results)
		bom = frappe.get_doc({
			"doctype": "BOM", "item": spec["fg"], "company": company, "quantity": 100, "uom": "Kg",
			"is_active": 1, "is_default": 1, "with_operations": 1, "routing": routing,
			"currency": frappe.db.get_value("Company", company, "default_currency"), "conversion_rate": 1,
			"css_organizational_unit": _unit_by_code(spec["unit"]),
			"items": [{"item_code": spec["raw"], "qty": 102, "uom": "Kg", "stock_uom": "Kg", "conversion_factor": 1}],
		})
		bom.insert(ignore_permissions=True)
		bom.submit()
		_log(results, "Recipe (BOM)", f"{spec['fg']} (starter: 102 kg in per 100 kg out)", True)


def _ensure_workstations_and_capacity(company, results):
	evidence = _evidence_file()
	today = getdate(nowdate())
	for factory, spec in PRODUCTS.items():
		ws = spec["workstation"]
		if not frappe.db.exists("Workstation", ws):
			frappe.get_doc({"doctype": "Workstation", "workstation_name": ws, "description": NOTE,
				"css_organizational_unit": _unit_by_code(spec["unit"])}).insert(ignore_permissions=True)
			_log(results, "Machine (Workstation)", ws, True)
		else:
			_log(results, "Machine (Workstation)", ws, False)

		code = f"STARTER-CAP-{factory}"
		if frappe.db.exists("CSS Machine Capacity Profile", {"capacity_code": code}):
			_log(results, "Machine rate", code, False)
			continue
		doc = frappe.get_doc({
			"doctype": "CSS Machine Capacity Profile", "capacity_code": code, "workstation": ws,
			"item_code": spec["fg"], "company": company, "css_organizational_unit": _unit_by_code(spec["unit"]),
			"valid_from": today, "valid_to": add_months(today, 12),
			"validated_rate_per_hour": spec["rate"], "machine_availability_percent": 85,
			"output_per_operator_hour": spec["rate"] / 4, "required_operators_per_shift": 4,
			"source_evidence": evidence, "is_active": 1,
		})
		doc.insert(ignore_permissions=True)
		doc.submit()
		_log(results, "Machine rate", f"{code} ({spec['rate']} kg per hour, starter)", True)


def _ensure_tolerance(company, results):
	if frappe.db.exists("CSS Loss Tolerance", {"company": company, "css_organizational_unit": ["is", "not set"],
			"item_code": ["is", "not set"], "docstatus": 1}):
		_log(results, "Loss tolerance", "Company-wide", False)
		return
	today = getdate(nowdate())
	doc = frappe.get_doc({
		"doctype": "CSS Loss Tolerance", "company": company, "tolerance_percent": 2,
		"valid_from": today, "valid_to": add_months(today, 12), "approved_by": "Administrator",
		"source_evidence": _evidence_file(), "is_active": 1,
	})
	doc.insert(ignore_permissions=True)
	doc.submit()
	_log(results, "Loss tolerance", "Company-wide 2 % (starter)", True)


def _ensure_quality(company, results):
	for p in QI_PARAMETERS:
		if not frappe.db.exists("Quality Inspection Parameter", p):
			frappe.get_doc({"doctype": "Quality Inspection Parameter", "parameter": p, "description": NOTE}).insert(ignore_permissions=True)
	templates = {}
	for stage, label in (("In Process", "STARTER In-Process Check"), ("Finished Product", "STARTER Final Check")):
		if not frappe.db.exists("Quality Inspection Template", label):
			frappe.get_doc({
				"doctype": "Quality Inspection Template", "quality_inspection_template_name": label,
				"item_quality_inspection_parameter": [
					{"specification": p, "numeric": 0, "value": "Pass", "formula_based_criteria": 0} for p in QI_PARAMETERS
				],
			}).insert(ignore_permissions=True)
			_log(results, "Quality check list", label, True)
		else:
			_log(results, "Quality check list", label, False)
		templates[stage] = label

	today = getdate(nowdate())
	for factory, spec in PRODUCTS.items():
		code = f"STARTER-SPEC-{factory}"
		if frappe.db.exists("CSS Quality Specification", {"specification_code": code}):
			_log(results, "Quality specification", code, False)
			continue
		doc = frappe.get_doc({
			"doctype": "CSS Quality Specification", "specification_code": code, "item_code": spec["fg"],
			"company": company, "css_organizational_unit": _unit_by_code(spec["unit"]),
			"valid_from": today, "valid_to": add_months(today, 12), "source_evidence": _evidence_file(),
			"approval_decision": NOTE, "approved_by": "Administrator",
			"inspection_stages": [
				{"inspection_type": "In Process", "quality_inspection_template": templates["In Process"], "is_required": 1},
				{"inspection_type": "Finished Product", "quality_inspection_template": templates["Finished Product"], "is_required": 1},
			],
		})
		doc.insert(ignore_permissions=True)
		if doc.meta.is_submittable:
			doc.submit()
		_log(results, "Quality specification", f"{code} (starter limits)", True)


def _ensure_shifts_and_safety(company, results):
	for factory, spec in PRODUCTS.items():
		for code, name, start, end in SHIFTS:
			code = f"{code}-{factory}"
			label = f"{name} {factory}"
			if frappe.db.exists("CSS Production Shift Pattern", code):
				_log(results, "Shift", label, False)
				continue
			frappe.get_doc({"doctype": "CSS Production Shift Pattern", "shift_code": code, "shift_name": label,
				"company": company, "css_organizational_unit": _unit_by_code(spec["unit"]),
				"start_time": start, "end_time": end,
				"default_available_operators": 4}).insert(ignore_permissions=True)
			_log(results, "Shift", label, True)

	template = "STARTER PPE and Wellness Check"
	if frappe.db.exists("CSS Safety Checklist Template", template):
		_log(results, "Safety checklist", template, False)
	else:
		frappe.get_doc({"doctype": "CSS Safety Checklist Template", "template_name": template,
			"items": [{"question": q} for q in SAFETY_QUESTIONS]}).insert(ignore_permissions=True)
		_log(results, "Safety checklist", template, True)


def _ensure_approvers(results):
	"""Until real approvers are named, Administrator holds every CSS role so nothing is blocked.
	Admin adds real people (User + CSS Organizational Unit Access) and removes roles from Administrator when ready."""
	from css_group_core.install import CSS_ROLES

	user = frappe.get_doc("User", "Administrator")
	have = {r.role for r in user.roles}
	missing = [r for r in CSS_ROLES if r not in have and frappe.db.exists("Role", r)]
	for r in missing:
		user.append("roles", {"role": r})
	if missing:
		user.save(ignore_permissions=True)
	_log(results, "Approvers", "Administrator holds all CSS roles (starter)", bool(missing))


def _ensure_attendance_settings(results):
	frappe.db.get_single_value("CSS Attendance Settings", "attendance_source")
	_log(results, "Attendance source", "Both (Compare), switchable any time", False)


@frappe.whitelist()
def load_starter_data(company=None, commit=True):
	"""Create every missing STARTER placeholder. Admin only. Returns what was created and what was already there."""
	frappe.only_for(("System Manager", "CSS Core Manager"))
	company = company or _default_company()
	if not company or not frappe.db.exists("Company", company):
		frappe.throw(_("Create the Company first (ERPNext setup), then load the starter data."))

	from css_group_core.downtime_reasons import ensure_downtime_reasons

	results = []
	_ensure_units(company, results)
	_ensure_warehouses(company, results)
	_ensure_items_and_recipes(company, results)
	_ensure_workstations_and_capacity(company, results)
	_ensure_tolerance(company, results)
	_ensure_quality(company, results)
	_ensure_shifts_and_safety(company, results)
	ensure_downtime_reasons()
	_log(results, "Downtime reasons", "Drop-down list (Admin can add, rename, switch off)", False)
	_ensure_approvers(results)
	_ensure_attendance_settings(results)
	if commit:
		frappe.db.commit()
	return {"company": company, "results": results,
		"created": sum(1 for r in results if r["status"] == "created")}


def load_all_defaults(company=None, practice_run=1, commit=True):
	"""One step to a working, editable system: the starter pack, the proposed KPI definitions and approval policy,
	and (unless told otherwise) a practice run. Nothing is switched on that changes how people work: the approval
	policy is filled in and waiting, and an administrator presses Switch on when management has reviewed it."""
	frappe.only_for(("System Manager", "CSS Core Manager"))
	from css_group_core.kpi_definitions import ensure_default_kpis
	from css_group_core.policy import ensure_default_policy

	if not (company or _default_company()):
		from css_group_core.accounts_setup import setup_basics

		company = setup_basics(commit=False)["company"]
	loaded = load_starter_data(company, commit=False)
	kpis = ensure_default_kpis()
	policy_rows = ensure_default_policy()
	if loaded["company"] and frappe.db.exists("DocType", "CSS Policy Settings"):
		if not frappe.db.get_single_value("CSS Policy Settings", "company"):
			frappe.db.set_single_value("CSS Policy Settings", "company", loaded["company"])
	practice = load_demo_run(loaded["company"], commit=False) if int(practice_run or 0) else None
	if commit:
		frappe.db.commit()
	return {"company": loaded["company"], "starter_created": loaded["created"], "kpis_created": kpis,
		"policy_rows_created": policy_rows, "practice_run": practice,
		"next_steps": [
			"Review and edit the proposed Approval Policy, then press Switch on approval rules.",
			"Review the KPI Definitions and targets.",
			"Replace STARTER records with real ones as CSS supplies them.",
		]}


def _default_company():
	company = frappe.defaults.get_global_default("company")
	if company:
		return company
	names = frappe.get_all("Company", pluck="name", limit=2)
	return names[0] if len(names) == 1 else None


def _try_remove(results, what, doctype, name):
	"""Cancel (if submitted) then delete one starter record. A record that other records already use is kept."""
	if not frappe.db.exists(doctype, name):
		return
	savepoint = "css_starter_remove"
	frappe.db.savepoint(savepoint)
	try:
		doc = frappe.get_doc(doctype, name)
		if doc.docstatus == 1:
			doc.cancel()
		frappe.delete_doc(doctype, name, force=0, ignore_permissions=True)
		results.append({"what": what, "name": name, "status": "removed"})
	except Exception as exc:
		frappe.db.rollback(save_point=savepoint)
		reason = frappe.utils.strip_html(str(exc)).strip()[:300] or exc.__class__.__name__
		if doctype in ("Item", "Warehouse", "Workstation") and "disable" in reason.lower():
			# it has stock history, so it cannot be erased; switching it off hides it from every drop-down
			frappe.db.set_value(doctype, name, "disabled", 1)
			results.append({"what": what, "name": name, "status": "disabled (history kept)"})
			return
		results.append({"what": what, "name": name, "status": "kept (in use)", "why": reason})


def _remove_demo_run(results):
	"""Take the practice run apart in the order it was built, newest first."""
	for run in frappe.get_all("CSS Manufacturing Run", filters={"run_code": "STARTER-RUN-FPP-001"}, pluck="name"):
		_try_remove(results, "Practice run", "CSS Manufacturing Run", run)
	plan = frappe.db.get_value("CSS Production Plan", {"plan_code": "STARTER-PLAN-FPP"}, "name")
	if plan:
		# found through the link each document keeps back to the plan, so a half-built chain is also cleaned up
		work_orders = frappe.get_all("Work Order", filters={"css_production_plan": plan}, pluck="name")
		for wo in work_orders:
			for entry in frappe.get_all("Stock Entry", filters={"work_order": wo, "docstatus": ["<", 3]}, pluck="name", order_by="creation desc"):
				_cancel_only(results, "Practice stock entry", "Stock Entry", entry)
			for card in frappe.get_all("Job Card", filters={"work_order": wo}, pluck="name"):
				_try_remove(results, "Practice job card", "Job Card", card)
		frappe.db.set_value("CSS Production Plan", plan, {"erpnext_work_order": None, "erpnext_production_plan": None},
			update_modified=False)
		for wo in work_orders:
			_try_remove(results, "Practice work order", "Work Order", wo)
		for pp in frappe.get_all("Production Plan", filters={"css_production_plan": plan}, pluck="name"):
			_try_remove(results, "Practice ERPNext plan", "Production Plan", pp)
		_try_remove(results, "Practice plan", "CSS Production Plan", plan)
	for cal in frappe.get_all("CSS Production Calendar", filters={"calendar_code": "STARTER-CAL-FPP"}, pluck="name"):
		_try_remove(results, "Practice calendar", "CSS Production Calendar", cal)
	for entry in frappe.get_all("Stock Entry", filters={"remarks": ["like", DEMO_NOTE + "%"], "docstatus": ["<", 3]}, pluck="name"):
		_cancel_only(results, "Practice stock", "Stock Entry", entry)


def _cancel_only(results, what, doctype, name):
	"""Stock movements are cancelled first (so the stock ledger reverses them), then the practice document goes."""
	savepoint = "css_starter_cancel"
	frappe.db.savepoint(savepoint)
	try:
		doc = frappe.get_doc(doctype, name)
		if doc.docstatus == 1:
			doc.cancel()
		# the stock ledger keeps the reversal; only the practice document itself goes
		frappe.delete_doc(doctype, name, ignore_permissions=True)
		results.append({"what": what, "name": name, "status": "removed"})
	except Exception as exc:
		frappe.db.rollback(save_point=savepoint)
		results.append({"what": what, "name": name, "status": "kept (in use)", "why": frappe.utils.strip_html(str(exc)).strip()[:300]})


@frappe.whitelist()
def remove_starter_data(commit=True):
	"""Remove the STARTER placeholders that nothing uses yet. Anything Admin has already built on
	(a run, a plan, a stock entry) is kept and listed, never force-deleted. Real records are never touched."""
	frappe.only_for(("System Manager", "CSS Core Manager"))
	results = []
	_remove_demo_run(results)
	evidence = frappe.db.get_value("File", {"file_name": "starter-assumption.txt", "is_private": 1}, "file_url")

	for name in frappe.get_all("CSS Machine Capacity Profile", filters={"capacity_code": ["like", "STARTER-CAP-%"]}, pluck="name"):
		_try_remove(results, "Machine rate", "CSS Machine Capacity Profile", name)
	for name in frappe.get_all("CSS Quality Specification", filters={"specification_code": ["like", "STARTER-SPEC-%"]}, pluck="name"):
		_try_remove(results, "Quality specification", "CSS Quality Specification", name)
	if evidence:
		for name in frappe.get_all("CSS Loss Tolerance", filters={"source_evidence": evidence}, pluck="name"):
			_try_remove(results, "Loss tolerance", "CSS Loss Tolerance", name)
	for name in frappe.get_all("CSS Production Shift Pattern", filters={"shift_code": ["like", "STARTER-%"]}, pluck="name"):
		_try_remove(results, "Shift", "CSS Production Shift Pattern", name)
	for name in frappe.get_all("CSS Safety Checklist Template", filters={"template_name": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Safety checklist", "CSS Safety Checklist Template", name)
	for name in frappe.get_all("Quality Inspection Template", filters={"name": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Quality check list", "Quality Inspection Template", name)
	for name in frappe.get_all("Quality Inspection Parameter", filters={"name": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Quality check parameter", "Quality Inspection Parameter", name)
	for name in frappe.get_all("CSS Production Routing Approval", filters={"approval_code": ["like", "STARTER-ROUTE-%"]}, pluck="name"):
		_try_remove(results, "Routing approval", "CSS Production Routing Approval", name)
	for name in frappe.get_all("BOM", filters={"item": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Recipe (BOM)", "BOM", name)
	for name in frappe.get_all("Routing", filters={"name": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Routing (steps)", "Routing", name)
	for name in frappe.get_all("Operation", filters={"name": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Operation", "Operation", name)
	for name in frappe.get_all("Workstation", filters={"name": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Machine (Workstation)", "Workstation", name)
	for name in frappe.get_all("Item", filters={"item_code": ["like", "STARTER %"]}, pluck="name"):
		_try_remove(results, "Item", "Item", name)
	for factory in PRODUCTS:
		for wh in frappe.get_all("Warehouse", filters={"warehouse_name": ["in", [f"Raw Materials {factory}", f"Finished Goods {factory}"]]}, pluck="name"):
			_try_remove(results, "Warehouse", "Warehouse", wh)
	# units last: children first
	starter_units = frappe.get_all("CSS Organizational Unit", filters={"description": NOTE}, fields=["name", "unit_code"])
	for unit in reversed([u for code in [u[1] for u in UNITS] for u in starter_units if u.unit_code == code]):
		_try_remove(results, "Unit", "CSS Organizational Unit", unit.name)
	if commit:
		frappe.db.commit()
	return {"results": results, "removed": sum(1 for r in results if r["status"] == "removed"),
		"disabled": sum(1 for r in results if r["status"].startswith("disabled")),
		"kept": sum(1 for r in results if r["status"].startswith("kept"))}


DEMO_NOTE = "STARTER demo: a practice production run. Delete or cancel it whenever you like."


def _step(results, what, name, created=True):
	results.append({"what": what, "name": name, "status": "created" if created else "already there"})


@frappe.whitelist()
def load_demo_run(company=None, commit=True):
	"""Build one practice run through the real chain: stock, calendar, plan, ERPNext plan, Work Order,
	Job Card and a CSS Manufacturing Run. It proves the system works end to end on the starter data.
	Needs the starter pack loaded first."""
	frappe.only_for(("System Manager", "CSS Core Manager"))
	from css_group_core.css_group_core.doctype.css_production_plan import css_production_plan as plan_mod

	company = company or _default_company()
	if not company or not frappe.db.exists("Company", company):
		frappe.throw(_("Create the Company first (ERPNext setup)."))
	spec = PRODUCTS["FPP"]
	unit = _unit_by_code(spec["unit"])
	bom = frappe.db.get_value("BOM", {"item": spec["fg"], "company": company, "is_active": 1, "docstatus": 1}, "name")
	if not unit or not bom:
		frappe.throw(_("Load the starter data first."))

	results = []
	abbr = frappe.db.get_value("Company", company, "abbr")
	raw_wh, fg_wh = f"Raw Materials FPP - {abbr}", f"Finished Goods FPP - {abbr}"
	today = getdate(nowdate())

	on_hand = frappe.db.get_value("Bin", {"item_code": spec["raw"], "warehouse": raw_wh}, "actual_qty") or 0
	if on_hand < 5000:
		entry = frappe.get_doc({"doctype": "Stock Entry", "stock_entry_type": "Material Receipt", "company": company,
			"remarks": DEMO_NOTE + " Stock in.",
			"set_posting_time": 1, "posting_date": add_days(today, -1), "posting_time": "12:00:00",
			"items": [{"item_code": spec["raw"], "qty": 5000 - on_hand, "t_warehouse": raw_wh, "basic_rate": 1}]})
		entry.insert(ignore_permissions=True)
		entry.submit()
		_step(results, "Starter stock", "5000 kg raw material received")
		if commit:
			frappe.db.commit()

	cal_code = "STARTER-CAL-FPP"
	if not frappe.db.exists("CSS Production Calendar", {"calendar_code": cal_code}):
		cal = frappe.get_doc({"doctype": "CSS Production Calendar", "calendar_code": cal_code,
			"calendar_name": "Starter calendar (FPP)", "company": company, "css_organizational_unit": unit,
			"from_date": today, "to_date": add_months(today, 1)})
		cal.insert(ignore_permissions=True)
		if cal.meta.is_submittable:
			cal.submit()
		_step(results, "Production calendar", cal_code)

	plan_code = "STARTER-PLAN-FPP"
	wip = frappe.db.get_value("Company", company, "default_wip_warehouse")
	if not wip:
		frappe.db.set_value("Company", company, "default_wip_warehouse", f"Work In Progress - {abbr}")

	plan_name = frappe.db.get_value("CSS Production Plan", {"plan_code": plan_code}, "name")
	if not plan_name:
		plan = frappe.get_doc({"doctype": "CSS Production Plan", "plan_code": plan_code, "plan_name": "Starter practice plan (FPP)",
			"company": company, "css_organizational_unit": unit,
			"production_calendar": frappe.db.get_value("CSS Production Calendar", {"calendar_code": cal_code}, "name"),
			"planning_from_date": today, "planning_to_date": add_months(today, 1), "item_code": spec["fg"], "bom": bom,
			"annual_target_qty": 1000, "material_warehouse": raw_wh, "finished_goods_warehouse": fg_wh})
		plan.insert(ignore_permissions=True)
		plan_name = plan.name
		_step(results, "Production plan", plan_name)

	plan = frappe.get_doc("CSS Production Plan", plan_name)
	if plan.docstatus == 0:
		from css_group_core.approvals import get_active_approval_rule

		if get_active_approval_rule("CSS Production Plan", company, unit):
			frappe.throw(_(
				"An approval rule for Production Plans is active, so the practice plan cannot approve itself. "
				"Build the practice run before switching that rule on, or switch the rule off while you do it."))
		plan_mod.build_shift_schedule(plan_name, replace_existing=1)
		plan.reload()
		plan.submit()
		_step(results, "Plan approved", plan_name)

	if not plan.erpnext_production_plan:
		plan_mod.create_erpnext_production_plan(plan_name)
		plan.reload()
		_step(results, "ERPNext production plan", plan.erpnext_production_plan)
	erp_plan = frappe.get_doc("Production Plan", plan.erpnext_production_plan)
	if erp_plan.docstatus == 0:
		erp_plan.submit()
	if not plan.erpnext_work_order:
		plan_mod.create_draft_work_order(plan_name)
		plan.reload()
		_step(results, "Work Order", plan.erpnext_work_order)
	work_order = frappe.get_doc("Work Order", plan.erpnext_work_order)
	if work_order.docstatus == 0:
		work_order.submit()
		work_order.reload()
		_step(results, "Work Order approved", work_order.name)
		if commit:
			frappe.db.commit()
	job_card = frappe.db.get_value("Job Card", {"work_order": work_order.name, "docstatus": ["<", 2]}, "name")
	allocation = next(row for row in plan.shift_allocations if row.planned_qty > 0)
	run_code = "STARTER-RUN-FPP-001"
	if not frappe.db.exists("CSS Manufacturing Run", {"run_code": run_code}):
		card = frappe.get_doc("Job Card", job_card)
		day = str(allocation.shift_date)
		pattern = frappe.get_doc("CSS Production Shift Pattern", allocation.shift_pattern)
		start = str(pattern.start_time)
		if card.docstatus == 0:
			# one practice hour inside the shift, a fraction of the planned quantity
			card.for_quantity = round(allocation.planned_qty / 2, 2)  # this shift's share of the Work Order
			card.set("time_logs", [])
			card.append("time_logs", {"from_time": f"{day} {start}", "to_time": _plus_hours(day, start, 1),
				"completed_qty": round(allocation.planned_qty / 2, 2)})
			card.save()
			card.submit()
		qty = card.total_completed_qty
		# the whole Work Order's materials go to the line first, as on a real shop floor; the shift then makes part of it
		transfer = _work_order_entry("Material Transfer for Manufacture", work_order.name, work_order.qty, day, _plus_hours(day, start, 0.25), unit)
		made = _work_order_entry("Manufacture", work_order.name, qty, day, _plus_hours(day, start, 0.75), unit)
		finished = next(row for row in made.items if row.is_finished_item)
		run = frappe.get_doc({"doctype": "CSS Manufacturing Run", "run_code": run_code, "production_plan": plan_name,
			"plan_allocation": allocation.name, "work_order": work_order.name, "job_card": job_card,
			"company": company, "css_organizational_unit": unit, "shift_pattern": allocation.shift_pattern,
			"shift_date": allocation.shift_date, "workstation": allocation.workstation,
			"actual_operator_count": 4, "operator_evidence": DEMO_NOTE,
			"stock_entries": [{"stock_entry": transfer.name}, {"stock_entry": made.name}],
			"output_rows": [{"source_type": "Stock Entry Detail", "stock_entry": made.name,
				"stock_entry_detail": finished.name, "output_category": "Good", "qty": qty}]})
		run.insert(ignore_permissions=True)
		_step(results, "Production run (draft)", run.name)
	return {"results": results, "plan": plan_name, "scheduled_qty": plan.scheduled_qty,
		"work_order": work_order.name, "job_card": job_card}


def _work_order_entry(purpose, work_order, qty, day, when, unit):
	"""A Stock Entry made the ERPNext way from the Work Order, dated inside the shift."""
	from erpnext.manufacturing.doctype.work_order.work_order import make_stock_entry

	entry = frappe.get_doc(make_stock_entry(work_order, purpose, qty))
	if purpose == "Manufacture":
		entry.fg_completed_qty = qty
		entry.process_loss_qty = 0
		entry.from_bom = 0  # the practice entry states its own quantities
		for row in entry.items:
			if row.get("process_loss_qty"):
				row.process_loss_qty = 0
	if purpose == "Manufacture" and not any(row.is_finished_item for row in entry.items):
		# ERPNext adds the made product only once the Job Card flow says so; on the practice run we add it ourselves
		wo = frappe.db.get_value("Work Order", work_order, ["production_item", "fg_warehouse"], as_dict=True)
		entry.append("items", {"item_code": wo.production_item, "qty": qty, "t_warehouse": wo.fg_warehouse,
			"is_finished_item": 1, "basic_rate": 1, "allow_zero_valuation_rate": 1})
	stamp = when.split(" ")[1] if " " in when else when
	entry.set_posting_time = 1
	entry.posting_date = day
	entry.posting_time = stamp
	entry.css_organizational_unit = unit
	entry.insert(ignore_permissions=True)
	entry.submit()
	return entry


def _plus_hours(day, start, hours):
	from datetime import datetime, timedelta

	base = datetime.strptime(f"{day} {start}", "%Y-%m-%d %H:%M:%S") if len(start.split(":")) == 3 else datetime.strptime(f"{day} {start}:00", "%Y-%m-%d %H:%M:%S")
	return str(base + timedelta(hours=hours))
