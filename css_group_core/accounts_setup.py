"""Company, currency and year basics, and an honest checklist of what accounts and inventory still need.

Nothing here invents tax rules, bank accounts, stock or opening balances. The chart of accounts is ERPNext's standard
template in naira, a proposed start for the accountant to review. The checklist says plainly what is done and who must supply the rest.
"""

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from css_group_core.organizational_unit_admin import ADMIN_ROLES

COMPANY = "CSS Group"
ABBR = "CSS"
CURRENCY = "NGN"
COUNTRY = "Nigeria"
PROPOSED = _("Proposed start. The accountant reviews it.")


def free_abbr(name):
	"""CSS for the real company; for anything else, its initials. Always an abbreviation no other company uses."""
	base = ABBR if name == COMPANY else ("".join(w[0] for w in name.split() if w) or ABBR).upper()[:5]
	candidate, n = base, 0
	while frappe.db.exists("Company", {"abbr": candidate}):
		n += 1
		candidate = f"{base}{n}"
	return candidate


def ensure_company(name=COMPANY):
	"""Create the company in naira with ERPNext's standard chart of accounts if it does not exist. Returns (name, created)."""
	if frappe.db.exists("Company", name):
		return name, False
	if frappe.db.exists("Currency", CURRENCY):
		frappe.db.set_value("Currency", CURRENCY, "enabled", 1)
	if not frappe.db.exists("Country", COUNTRY):
		frappe.throw(_("The country {0} is not in this system's country list.").format(COUNTRY))
	frappe.get_doc({
		"doctype": "Company", "company_name": name, "abbr": free_abbr(name),
		"default_currency": CURRENCY, "country": COUNTRY, "create_chart_of_accounts_based_on": "Standard Template",
		"chart_of_accounts": "Standard",
	}).insert(ignore_permissions=True)
	return name, True


def ensure_fiscal_year(company):
	"""A calendar-year fiscal year that covers today for this company, if none does. Returns (name, created).
	ERPNext applies a fiscal year to a company only when it lists no companies or lists that one, so the check is per company."""
	from erpnext.accounts.utils import get_fiscal_year

	today = getdate(nowdate())
	try:
		found = get_fiscal_year(today, company=company) if company and frappe.db.exists("Company", company) else None
	except Exception:
		found = None
	if found:
		return found[0], False
	if not (company and frappe.db.exists("Company", company)):
		existing = frappe.db.sql(
			"select name from `tabFiscal Year` where %s between year_start_date and year_end_date and disabled = 0 limit 1", today)
		if existing:
			return existing[0][0], False
	name = str(today.year)
	if frappe.db.exists("Fiscal Year", name):
		name = f"{today.year} {company}" if company else name
		if frappe.db.exists("Fiscal Year", name):
			return name, False
	doc = {"doctype": "Fiscal Year", "year": name, "year_start_date": f"{today.year}-01-01", "year_end_date": f"{today.year}-12-31"}
	if company and frappe.db.exists("Company", company):
		doc["companies"] = [{"company": company}]
	frappe.get_doc(doc).insert(ignore_permissions=True)
	return name, True


def roll_fiscal_year(commit=True):
	"""Daily job: when a new year starts and a company has no fiscal year covering today, create it, so postings never fail on 1 January.
	Does nothing on a site that has no fiscal years at all (accounts not set up yet)."""
	if not frappe.db.count("Fiscal Year"):
		return None
	made = []
	for company in frappe.get_all("Company", pluck="name"):
		name, created = ensure_fiscal_year(company)
		if created:
			made.append(name)
	if made and commit:
		frappe.db.commit()
	return made


@frappe.whitelist()
def load_accounts_basics(company=None):
	frappe.only_for(("System Manager", "CSS Core Manager"))
	return setup_basics(company or COMPANY)


def setup_basics(company=COMPANY, commit=True):
	name, company_created = ensure_company(company)
	year, year_created = ensure_fiscal_year(name)
	if commit:
		frappe.db.commit()
	return {"company": name, "company_created": company_created, "fiscal_year": year, "fiscal_year_created": year_created,
		"note": _("The chart of accounts is ERPNext's standard template in naira. Your accountant must review it, set up tax, bank accounts and opening balances.")}


def readiness(company=COMPANY):
	"""Rows of (area, check, status, what we see, who). Status is Done, Proposed, Needs CSS or Needs accountant."""
	rows = []

	def add(area, check, status, seen, who):
		rows.append({"area": area, "check": check, "status": status, "seen": seen, "who": who})

	exists = bool(frappe.db.exists("Company", company))
	add(_("Company"), _("Company exists"), _("Done") if exists else _("Needs CSS"),
		company if exists else _("Not created. Press Set up company basics on Starter Setup."), _("Administrator"))
	if not exists:
		return rows
	c = frappe.db.get_value("Company", company, ["default_currency", "country"], as_dict=True)
	add(_("Company"), _("Currency is naira"), _("Done") if c.default_currency == CURRENCY else _("Needs accountant"),
		f"{c.default_currency}, {c.country}", _("Accountant"))
	today = getdate(nowdate())
	fy = frappe.db.sql("select name from `tabFiscal Year` where %s between year_start_date and year_end_date and disabled = 0 limit 1", today)
	add(_("Accounts"), _("Fiscal year covers today"), _("Done") if fy else _("Needs accountant"), fy[0][0] if fy else _("None"), _("Accountant"))
	n_accounts = frappe.db.count("Account", {"company": company})
	add(_("Accounts"), _("Chart of accounts"), _("Proposed") if n_accounts else _("Needs accountant"),
		_("{0} accounts from ERPNext's standard template. {1}").format(n_accounts, PROPOSED) if n_accounts else _("None"), _("Accountant"))
	banks = frappe.db.count("Account", {"company": company, "account_type": "Bank", "is_group": 0})
	cash = frappe.db.count("Account", {"company": company, "account_type": "Cash", "is_group": 0})
	add(_("Accounts"), _("Real bank accounts"), _("Done") if banks else _("Needs accountant"),
		_("{0} bank accounts, {1} cash accounts (the template's cash account is not a bank account)").format(banks, cash), _("Accountant"))
	found = []
	for template, child in (("Sales Taxes and Charges Template", "Sales Taxes and Charges"),
			("Purchase Taxes and Charges Template", "Purchase Taxes and Charges")):
		found += frappe.db.sql(
			f"select t.name, max(c.rate) from `tab{template}` t join `tab{child}` c on c.parent = t.name "
			f"where t.company = %s and c.rate > 0 group by t.name", company)
	if found:
		listed = ", ".join(f"{n} ({float(r):g}%)" for n, r in found)
		add(_("Accounts"), _("VAT and withholding tax templates"), _("Needs accountant"),
			_("ERPNext made these automatically: {0}. They are not CSS's tax rules: the standard Nigerian VAT rate has been 7.5% since 2020, "
				"so the accountant must check every rate and add withholding tax.").format(listed), _("Accountant"))
	else:
		add(_("Accounts"), _("VAT and withholding tax templates"), _("Needs accountant"),
			_("None. No tax rule is invented by the system."), _("Accountant"))
	gl = frappe.db.count("GL Entry", {"company": company, "is_cancelled": 0})
	add(_("Accounts"), _("Opening balances posted"), _("Done") if gl else _("Needs accountant"), _("{0} accounting entries").format(gl), _("Accountant"))

	starter = frappe.db.count("Item", {"description": ["like", "STARTER%"]})
	real = frappe.db.count("Item", {"disabled": 0}) - starter
	add(_("Inventory"), _("Real items with codes and units"), _("Done") if real > 0 else _("Needs CSS"),
		_("{0} real items, {1} STARTER placeholders").format(real, starter), _("CSS"))
	whs = frappe.db.count("Warehouse", {"company": company, "is_group": 0})
	add(_("Inventory"), _("Warehouses"), _("Done") if whs else _("Needs CSS"), _("{0} warehouses (starter ones are labelled)").format(whs), _("CSS"))
	opening = frappe.db.count("Stock Ledger Entry", {"company": company, "is_cancelled": 0})
	add(_("Inventory"), _("Opening stock counted and entered"), _("Done") if opening else _("Needs CSS"),
		_("{0} stock entries").format(opening), _("CSS storekeepers"))
	method = frappe.db.get_single_value("Stock Settings", "valuation_method")
	add(_("Inventory"), _("Stock valuation method"), _("Proposed") if method else _("Needs accountant"),
		(method or _("Not set")) + " " + _("(ERPNext default). The accountant confirms it before real stock is valued."), _("Accountant"))
	negative = frappe.db.get_single_value("Stock Settings", "allow_negative_stock")
	overrides = frappe.db.count("Item", {"is_stock_item": 1, "disabled": 0, "allow_negative_stock": 1})
	if negative or overrides:
		seen = _("Negative stock is allowed: the stock records can show more issued than received.")
		if negative:
			seen += " " + _("Switch it off in Stock Settings.")
		if overrides:
			seen += " " + _("{0} items have their own Allow Negative Stock tick; untick it on each.").format(overrides)
	else:
		seen = _("Issuing more than is in stock is refused, so the records cannot show impossible stock.")
	add(_("Inventory"), _("Stock cannot go below zero"), _("Needs CSS") if (negative or overrides) else _("Done"), seen, _("Administrator"))
	add(_("Buying and selling"), _("Suppliers"), _("Done") if frappe.db.count("Supplier") else _("Needs CSS"),
		_("{0} suppliers").format(frappe.db.count("Supplier")), _("CSS"))
	add(_("Buying and selling"), _("Customers"), _("Done") if frappe.db.count("Customer") else _("Needs CSS"),
		_("{0} customers").format(frappe.db.count("Customer")), _("CSS"))
	hrms = "hrms" in frappe.get_installed_apps()
	add(_("People"), _("Payroll and leave (HRMS)"), _("Done") if hrms else _("Needs CSS"),
		_("Installed") if hrms else _("Not installed. Attendance is measured through the RMS link only; pay is not calculated here."), _("CSS to decide"))
	users = frappe.db.count("User", {"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]})
	add(_("People"), _("Named users with roles"), _("Done") if users else _("Needs CSS"), _("{0} users").format(users), _("Administrator"))
	return rows


def require_manager():
	if frappe.session.user != "Administrator" and not set(frappe.get_roles()).intersection(ADMIN_ROLES):
		frappe.throw(_("Only CSS Core Managers and System Managers can read the readiness checklist."), frappe.PermissionError)
