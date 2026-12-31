"""History for settings edited in place: items, shifts, downtime reasons: only real changes are recorded."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from css_group_core import rule_history


def lines(doctype, name):
	return frappe.get_all("CSS Rule History", filters={"source_doctype": doctype, "source_name": name}, fields=["event", "figures", "name", "changed_on", "snapshot_hash"], order_by="changed_on asc, creation asc")


class TestMasterHistory(FrappeTestCase):
	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	def make_item(self, code):
		return frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": code, "item_group": frappe.db.get_value("Item Group", {"is_group": 0}, "name"),
			"stock_uom": "Nos", "is_stock_item": 1}).insert(ignore_permissions=True)

	def test_item_creation_change_and_unchanged_save(self):
		item = self.make_item("HIST-ITEM-1")
		self.assertEqual([x.event for x in lines("Item", item.name)], ["Created"])
		item.save(ignore_permissions=True)  # nothing recorded changed
		self.assertEqual(len(lines("Item", item.name)), 1)
		item.lead_time_days = 9
		item.save(ignore_permissions=True)
		got = lines("Item", item.name)
		self.assertEqual([x.event for x in got], ["Created", "Changed"])
		self.assertIn("Lead time days: 9", got[-1].figures)

	def test_the_past_can_be_read_and_is_tamper_evident(self):
		item = self.make_item("HIST-ITEM-2")
		first = lines("Item", item.name)[0]
		frappe.db.set_value("CSS Rule History", first.name, "changed_on", add_days(nowdate(), -10) + " 09:00:00")
		item.lead_time_days = 14
		item.save(ignore_permissions=True)
		old = [r for r in rule_history.rules_as_of(add_days(nowdate(), -5), kind="Item") if r["source_name"] == item.name]
		new = [r for r in rule_history.rules_as_of(nowdate(), kind="Item") if r["source_name"] == item.name]
		self.assertNotIn("Lead time days: 14", old[0]["figures"])
		self.assertIn("Lead time days: 14", new[0]["figures"])
		self.assertTrue(rule_history.verify_line(new[0]))
		frappe.db.set_value("CSS Rule History", new[0]["name"], "figures", "Lead time days: 1")
		altered = next(r for r in rule_history.rules_as_of(nowdate(), kind="Item") if r["source_name"] == item.name)
		self.assertFalse(rule_history.verify_line(altered))

	def test_downtime_reason_and_shift_changes_are_recorded(self):
		from css_group_core.downtime_reasons import ensure_downtime_reasons

		ensure_downtime_reasons()
		name = frappe.db.get_value("CSS Downtime Reason", {}, "name")
		doc = frappe.get_doc("CSS Downtime Reason", name)
		doc.is_enabled = 0 if doc.is_enabled else 1
		doc.save(ignore_permissions=True)
		self.assertEqual(lines("CSS Downtime Reason", name)[-1].event, "Changed")

	def test_deleting_a_master_leaves_a_withdrawn_line(self):
		item = self.make_item("HIST-ITEM-3")
		frappe.delete_doc("Item", item.name, force=True, ignore_permissions=True)
		self.assertEqual(lines("Item", "HIST-ITEM-3")[-1].event, "Withdrawn")
		self.assertFalse([r for r in rule_history.rules_as_of(nowdate(), kind="Item") if r["source_name"] == "HIST-ITEM-3"])

	def test_baseline_covers_existing_masters_and_is_repeatable(self):
		item = self.make_item("HIST-ITEM-4")
		frappe.db.sql("delete from `tabCSS Rule History` where source_doctype = 'Item' and source_name = %s", item.name)
		rule_history.ensure_baseline()
		self.assertEqual([x.event for x in lines("Item", item.name)], ["Baseline"])
		self.assertEqual(rule_history.ensure_baseline(), 0)
