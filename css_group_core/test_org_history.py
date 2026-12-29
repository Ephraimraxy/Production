"""Organization history: every structural change is recorded, cannot be altered, and the tree can be viewed as of a past date."""
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from css_group_core import org_history
from css_group_core.test_security_review import make_user, remove_users

CODE = "ORGH-UNIT"


class TestOrgHistory(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		if not self.company:
			self.skipTest("needs the CSS Group company")
		frappe.db.delete("CSS Organizational Unit History", {"unit": CODE})
		frappe.db.delete("CSS Organizational Unit", {"name": CODE})
		unit = frappe.get_doc({"doctype": "CSS Organizational Unit", "unit_code": CODE, "unit_name": "Original name",
			"unit_type": "Production Unit", "company": self.company, "is_active": 1})
		unit.flags.ignore_validate = True
		unit.insert(ignore_permissions=True)

	def _lines(self):
		return frappe.get_all("CSS Organizational Unit History", filters={"unit": CODE}, fields=["*"], order_by="creation asc, name asc")

	def _change(self, **values):
		unit = frappe.get_doc("CSS Organizational Unit", CODE)
		unit.update(values)
		unit.flags.ignore_validate = True
		unit.save(ignore_permissions=True)

	def test_creating_a_unit_writes_one_intact_line(self):
		lines = self._lines()
		self.assertEqual([l.event for l in lines], ["Created"])
		self.assertTrue(org_history.verify_line(lines[0]))
		self.assertEqual(lines[0].unit_name, "Original name")

	def test_only_structural_changes_are_recorded_and_the_reason_is_kept(self):
		self._change(description="just a note")
		self.assertEqual(len(self._lines()), 1)
		self._change(unit_name="Renamed", change_reason="Merged two lines")
		lines = self._lines()
		self.assertEqual([l.event for l in lines], ["Created", "Changed"])
		self.assertEqual((lines[1].unit_name, lines[1].change_reason, lines[1].changed_by), ("Renamed", "Merged two lines", "Administrator"))
		self._change(is_active=0, change_reason="Closed")
		self.assertEqual(self._lines()[-1].is_active, 0)

	def test_history_cannot_be_added_by_hand_or_edited(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "CSS Organizational Unit History", "unit": CODE, "event": "Changed",
				"changed_on": frappe.utils.now_datetime()}).insert(ignore_permissions=True)
		line = frappe.get_doc("CSS Organizational Unit History", self._lines()[0].name)
		line.unit_name = "Sneaky"
		with self.assertRaises(frappe.ValidationError):
			line.save(ignore_permissions=True)

	def test_the_tree_can_be_viewed_as_of_a_past_date(self):
		first, second = self._lines()[0], None
		frappe.db.set_value("CSS Organizational Unit History", first.name, "changed_on", f"{add_days(nowdate(), -20)} 09:00:00")
		self._change(unit_name="New name", change_reason="Rebrand")
		second = self._lines()[-1]
		frappe.db.set_value("CSS Organizational Unit History", second.name, "changed_on", f"{add_days(nowdate(), -5)} 09:00:00")

		def name_on(day):
			rows = [r for r in org_history.structure_as_of(day, self.company) if r["unit"] == CODE]
			return rows[0]["unit_name"] if rows else None

		self.assertIsNone(name_on(add_days(nowdate(), -30)))  # did not exist yet
		self.assertEqual(name_on(add_days(nowdate(), -10)), "Original name")
		self.assertEqual(name_on(add_days(nowdate(), -5)), "New name")  # the whole of the change day counts
		self.assertEqual(name_on(nowdate()), "New name")

	def test_an_altered_line_is_detected(self):
		line = self._lines()[0]
		frappe.db.set_value("CSS Organizational Unit History", line.name, "unit_name", "Edited in the database")
		row = frappe.get_all("CSS Organizational Unit History", filters={"name": line.name}, fields=["*"])[0]
		self.assertFalse(org_history.verify_line(row))

	def test_baseline_is_added_once_for_units_without_history(self):
		frappe.db.delete("CSS Organizational Unit History", {"unit": CODE})
		org_history.ensure_baseline()
		org_history.ensure_baseline()
		lines = self._lines()
		self.assertEqual([l.event for l in lines], ["Baseline"])
		self.assertTrue(org_history.verify_line(lines[0]))

	def test_only_managers_can_read_the_history_view(self):
		from css_group_core.css_group_core.report.css_organization_as_of.css_organization_as_of import execute

		frappe.set_user(make_user("orghnone", ["CSS Production Planner"]))
		with self.assertRaises(frappe.PermissionError):
			org_history.get_structure_as_of(nowdate())
		with self.assertRaises(frappe.PermissionError):
			execute({"as_of": nowdate()})
		frappe.set_user(make_user("orghmgr", ["CSS Core Manager"]))
		columns, rows, message = execute({"as_of": nowdate(), "company": self.company})
		self.assertIn(CODE, [r["unit"] for r in rows])
		self.assertTrue(columns and message)
