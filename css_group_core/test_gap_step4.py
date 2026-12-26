from datetime import date
from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import permissions
from css_group_core.substitution import (
	find_approved_substitute,
	unplanned_items,
	validate_stock_entry_substitutes,
)

APPROVALS = [{"item": "BEANS", "substitute_item": "GNC", "ratio": 1.5,
	"valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)}]


class TestSubstitutionLookup(TestCase):
	def test_find(self):
		self.assertEqual(find_approved_substitute(APPROVALS, "GNC", {"BEANS", "SALT"}, "2026-06-01"), "BEANS")
		self.assertIsNone(find_approved_substitute(APPROVALS, "GNC", {"SALT"}, "2026-06-01"))
		self.assertIsNone(find_approved_substitute(APPROVALS, "GNC", {"BEANS"}, "2027-01-01"))
		self.assertIsNone(find_approved_substitute(APPROVALS, "GNC", {"BEANS"}, date(2025, 12, 31)))
		self.assertIsNone(find_approved_substitute([], "GNC", {"BEANS"}, "2026-06-01"))

	def test_unplanned(self):
		self.assertEqual(unplanned_items(["A", "B", "B"], ["A"]), ["B"])
		self.assertEqual(unplanned_items([], ["A"]), [])


class FakeEntry:
	"""A stand-in for a Stock Entry with attribute access and .get, like a real document."""

	def __init__(self, values):
		self.__dict__.update(values)

	def get(self, name, default=None):
		return self.__dict__.get(name, default)


class TestStockEntryBlock(FrappeTestCase):
	def entry(self, items, purpose="Material Transfer for Manufacture", **kw):
		values = {"purpose": purpose, "work_order": "WO-1", "is_return": 0, "company": "CSS Group",
			"posting_date": "2026-06-01", **kw}
		doc = FakeEntry(values)
		doc.items = [frappe._dict(item_code=i, s_warehouse="Store") for i in items]
		return doc

	def run_check(self, doc, planned, approvals):
		def fake(doctype, **kwargs):
			return [frappe._dict(item_code=i) for i in planned] if doctype == "Work Order Item" else [
				frappe._dict(**a) for a in approvals]
		with patch("frappe.get_all", side_effect=fake):
			validate_stock_entry_substitutes(doc)

	def test_planned_items_pass(self):
		self.run_check(self.entry(["BEANS"]), ["BEANS"], [])

	def test_unapproved_substitute_blocked(self):
		with self.assertRaises(frappe.ValidationError):
			self.run_check(self.entry(["GNC"]), ["BEANS"], [])

	def test_approved_substitute_passes(self):
		self.run_check(self.entry(["GNC"]), ["BEANS"], APPROVALS)

	def test_other_purposes_and_returns_not_checked(self):
		# a Manufacture entry is now checked too (see test_starter_setup); returns and non-Work-Order entries are not
		self.run_check(self.entry(["GNC"], is_return=1), ["BEANS"], [])
		self.run_check(self.entry(["GNC"], work_order=None), ["BEANS"], [])


class TestScopingForNewDoctypes(FrappeTestCase):
	def test_registered_and_functional(self):
		for doctype in ("CSS Energy Reading", "CSS Spare Part Watch"):
			self.assertIn(doctype, permissions.SCOPED_DOCTYPES)
			hook = permissions.SCOPED_QUERY_HOOKS[doctype]
			self.assertTrue(callable(getattr(permissions, hook)))
			self.assertTrue(frappe.get_meta(doctype).has_field("css_organizational_unit"))
			self.assertIn(doctype, frappe.get_hooks("has_permission"))
			self.assertIn(doctype, frappe.get_hooks("doc_events"))

	def test_energy_reading_still_saves_for_admin(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc({"doctype": "CSS Energy Reading", "company": "CSS Group", "reading_date": "2026-12-01",
			"grid_kwh": 10}).insert()
		self.assertEqual(doc.total_kwh, 10)


class TestOfflineApply(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def submit(self, cid, kind, payload, when="2026-12-01 09:00:00"):
		from css_group_core.offline_entry import submit_offline_entries
		submit_offline_entries([{"client_id": cid, "entry_type": kind, "entered_at": when, "payload": payload}])
		return frappe.db.get_value("CSS Offline Entry", {"client_id": cid}, "name")

	def test_attendance_applied_and_updated(self):
		from css_group_core.offline_review import review_offline_entry
		name = self.submit("ap-att-1", "Attendance", {"employee": "E9", "minutes": "500", "details": "x"})
		self.assertEqual(review_offline_entry(name, "Applied"), "Applied")
		rec = frappe.get_all("CSS Attendance Record", filters={"employee_ref": "E9", "source": "Production App Records"},
			fields=["minutes_present", "attendance_date"])
		self.assertEqual((rec[0].minutes_present, str(rec[0].attendance_date)), (500, "2026-12-01"))
		self.assertTrue(frappe.db.get_value("CSS Offline Entry", name, "applied_reference"))
		name2 = self.submit("ap-att-2", "Attendance", {"employee": "E9", "minutes": "510", "details": "x"})
		review_offline_entry(name2, "Applied")
		self.assertEqual(frappe.db.count("CSS Attendance Record", {"employee_ref": "E9", "source": "Production App Records"}), 1)

	def test_incomplete_or_unknown_entries_stay_pending(self):
		from css_group_core.offline_review import review_offline_entry
		bad_att = self.submit("ap-bad-1", "Attendance", {"employee": "", "minutes": "5000", "details": "x"})
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(bad_att, "Applied")
		self.assertEqual(frappe.db.get_value("CSS Offline Entry", bad_att, "status"), "Pending Review")
		no_run = self.submit("ap-bad-2", "Downtime", {"run": "NOPE", "reason": "x", "minutes": "30", "details": "x"})
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(no_run, "Applied")
		missing = self.submit("ap-bad-3", "Downtime", {"details": "x"})
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(missing, "Applied")
		self.assertEqual(frappe.db.get_value("CSS Offline Entry", missing, "status"), "Pending Review")

	def test_note_is_reviewed_by_hand(self):
		from css_group_core.offline_review import review_offline_entry
		name = self.submit("ap-note-1", "Note", {"details": "belt noisy"})
		self.assertEqual(review_offline_entry(name, "Applied", "seen"), "Applied")
		self.assertFalse(frappe.db.get_value("CSS Offline Entry", name, "applied_reference"))


class TestAttendanceFeedRole(FrappeTestCase):
	def test_feed_role_is_least_privilege(self):
		self.assertTrue(frappe.db.exists("Role", "CSS Attendance Feed"))
		perms = frappe.get_all("DocPerm", filters={"role": "CSS Attendance Feed"}, fields=["parent", "write", "create", "delete", "submit"])
		self.assertEqual({p.parent for p in perms}, {"CSS Attendance Record"})
		self.assertFalse(any(p.delete or p.submit for p in perms))

	def test_import_rejects_bad_rows_without_stopping(self):
		from css_group_core.attendance_store import import_rms_attendance
		frappe.set_user("Administrator")
		out = import_rms_attendance([{"employee": "Z1", "date": "2026-12-03", "minutes_present": 480}, {"employee": "Z2"}, "junk"])
		self.assertEqual((out["saved"], len(out["errors"])), (1, 2))
