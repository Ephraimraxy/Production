"""Company basics and the readiness checklist: created once, never invent accounting facts, say plainly what is missing."""
import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import accounts_setup
from css_group_core.test_security_review import make_user, remove_users


class TestAccountsSetup(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_basics_create_a_naira_company_once_and_repeating_changes_nothing(self):
		name = "Basics Test Co"
		self.assertFalse(frappe.db.exists("Company", name))
		first = accounts_setup.setup_basics(name, commit=False)
		self.assertTrue(first["company_created"])
		self.assertEqual(frappe.db.get_value("Company", name, ["default_currency", "country"]), ("NGN", "Nigeria"))
		self.assertGreater(frappe.db.count("Account", {"company": name}), 20)
		second = accounts_setup.setup_basics(name, commit=False)
		self.assertFalse(second["company_created"])
		self.assertFalse(second["fiscal_year_created"])

	def test_an_abbreviation_already_in_use_is_never_reused(self):
		holder = frappe.db.get_value("Company", {}, "name")
		frappe.db.set_value("Company", holder, "abbr", "ZZQ")
		self.assertEqual(accounts_setup.free_abbr("Zed Zed Qux"), "ZZQ1")
		accounts_setup.setup_basics("Zed Zed Qux", commit=False)
		self.assertEqual(frappe.db.get_value("Company", "Zed Zed Qux", "abbr"), "ZZQ1")
		self.assertEqual(accounts_setup.free_abbr("Zed Zed Qux"), "ZZQ2")

	def test_a_fiscal_year_covers_today_afterwards(self):
		accounts_setup.ensure_fiscal_year("x")
		today = frappe.utils.getdate(frappe.utils.nowdate())
		self.assertTrue(frappe.db.sql("select name from `tabFiscal Year` where %s between year_start_date and year_end_date", today))

	def test_the_checklist_never_claims_what_was_not_done(self):
		name = "Basics Check Co"
		accounts_setup.setup_basics(name, commit=False)
		rows = {r["check"]: r for r in accounts_setup.readiness(name)}
		self.assertEqual(rows["Company exists"]["status"], "Done")
		self.assertEqual(rows["Currency is naira"]["status"], "Done")
		self.assertEqual(rows["Chart of accounts"]["status"], "Proposed")
		for check in ("VAT and withholding tax templates", "Opening balances posted", "Real bank accounts"):
			self.assertEqual(rows[check]["status"], "Needs accountant", check)
		self.assertEqual(rows["Opening stock counted and entered"]["status"], "Needs CSS")
		self.assertEqual(rows["Stock valuation method"]["status"] in ("Proposed", "Needs accountant"), True)

	def test_automatic_tax_templates_are_flagged_not_trusted(self):
		name = "Basics Tax Co"
		accounts_setup.setup_basics(name, commit=False)
		row = {r["check"]: r for r in accounts_setup.readiness(name)}["VAT and withholding tax templates"]
		self.assertEqual(row["status"], "Needs accountant")
		self.assertIn("7.5%", row["seen"])
		self.assertIn("accountant must check", row["seen"])

	def test_one_click_setup_finds_or_creates_the_company_when_none_is_the_default(self):
		from unittest.mock import patch

		from css_group_core import starter_setup

		with patch.object(starter_setup, "_default_company", return_value=None):
			out = starter_setup.load_all_defaults(practice_run=0, commit=False)
		self.assertEqual(out["company"], accounts_setup.COMPANY)
		self.assertTrue(frappe.db.exists("Company", accounts_setup.COMPANY))
		self.assertEqual(frappe.db.get_value("Company", accounts_setup.COMPANY, "default_currency") in ("NGN", "INR", "USD", "EUR"), True)

	def test_a_missing_company_is_reported_not_hidden(self):
		rows = accounts_setup.readiness("No Such Company")
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["status"], "Needs CSS")

	def test_only_managers_can_set_up_or_read(self):
		from css_group_core.css_group_core.report.css_readiness_checklist.css_readiness_checklist import execute

		frappe.set_user(make_user("acctplain", ["CSS Production Planner"]))
		try:
			with self.assertRaises(frappe.PermissionError):
				accounts_setup.load_accounts_basics()
			with self.assertRaises(frappe.PermissionError):
				execute({})
		finally:
			frappe.set_user("Administrator")
		columns, rows, message = execute({"company": "No Such Company"})
		self.assertTrue(columns and rows and message)
