import json
from pathlib import Path
from unittest import TestCase

from frappe.tests.utils import FrappeTestCase

from css_group_core.attendance_source import APP, BOTH, RMS, resolve_attendance

RMS_ROWS = [{"employee": "A", "date": "2026-12-01", "minutes_present": 540},
	{"employee": "B", "date": "2026-12-01", "minutes_present": 500}]
APP_ROWS = [{"employee": "A", "date": "2026-12-01", "minutes_present": 480},
	{"employee": "C", "date": "2026-12-01", "minutes_present": 530}]


class TestAttendanceSource(TestCase):
	def test_rms_only(self):
		r = resolve_attendance(RMS, RMS_ROWS, APP_ROWS)
		self.assertEqual([x["employee"] for x in r["rows"]], ["A", "B"])
		self.assertEqual(r["flags"], [])

	def test_app_only(self):
		r = resolve_attendance(APP, RMS_ROWS, APP_ROWS)
		self.assertEqual([x["employee"] for x in r["rows"]], ["A", "C"])

	def test_both_flags_without_overwriting(self):
		r = resolve_attendance(BOTH, RMS_ROWS, APP_ROWS)
		issues = {(f["employee"], f["issue"]) for f in r["flags"]}
		self.assertEqual(issues, {("A", "Times differ"), ("B", "Missing in production app records"),
			("C", "Missing in CSS-RMS fingerprint")})
		self.assertEqual({x["employee"]: x["minutes_present"] for x in r["rows"]}["A"], 480)

	def test_within_tolerance_not_flagged(self):
		r = resolve_attendance(BOTH, RMS_ROWS[:1], APP_ROWS[:1], tolerance_minutes=60)
		self.assertEqual(r["flags"], [])

	def test_bad_input(self):
		with self.assertRaises(ValueError):
			resolve_attendance("Other", [], [])
		with self.assertRaises(ValueError):
			resolve_attendance(RMS, [{"employee": "A", "date": "d", "minutes_present": -1}], [])

	def test_empty(self):
		self.assertEqual(resolve_attendance(BOTH, [], []), {"rows": [], "flags": []})


class TestToleranceAdminOnly(TestCase):
	def test_only_admin_roles_can_write(self):
		p = Path(__file__).parent / "css_group_core/doctype/css_loss_tolerance/css_loss_tolerance.json"
		perms = json.loads(p.read_text())["permissions"]
		writers = {x["role"] for x in perms if x.get("write") or x.get("create") or x.get("submit")}
		self.assertEqual(writers, {"System Manager", "CSS Core Manager"})


class TestOfflineEntry(TestCase):
	def test_validate(self):
		from css_group_core.offline_entry import minutes_late, validate_entry
		ok = {"client_id": "x1", "entry_type": "Downtime", "entered_at": "2026-12-01 08:00:00", "payload": {"a": 1}}
		self.assertEqual(validate_entry(ok)["client_id"], "x1")
		for bad in ({**ok, "client_id": ""}, {**ok, "entry_type": "Other"}, {**ok, "entered_at": "nope"},
				{**ok, "payload": {}}, "text"):
			with self.assertRaises(ValueError):
				validate_entry(bad)
		from frappe.utils import get_datetime
		self.assertEqual(minutes_late(get_datetime("2026-12-01 08:00:00"), get_datetime("2026-12-01 10:30:00")), 150)
		self.assertEqual(minutes_late(get_datetime("2026-12-01 10:00:00"), get_datetime("2026-12-01 08:00:00")), 0)


class TestOfflineEntryDB(FrappeTestCase):
	def test_batch_is_idempotent_and_isolated(self):
		import frappe

		from css_group_core.offline_entry import submit_offline_entries
		frappe.set_user("Administrator")
		good = {"client_id": "t-dup-1", "entry_type": "Note", "entered_at": "2026-12-01 08:00:00", "payload": {"d": "x"}}
		bad = {"client_id": "t-bad-1", "entry_type": "Nope", "entered_at": "2026-12-01 08:00:00", "payload": {"d": "x"}}
		first = {r["client_id"]: r["status"] for r in submit_offline_entries([good, bad])}
		self.assertEqual(first, {"t-dup-1": "saved", "t-bad-1": "error"})
		second = submit_offline_entries([good])
		self.assertEqual(second[0]["status"], "duplicate")
		self.assertEqual(frappe.db.count("CSS Offline Entry", {"client_id": "t-dup-1"}), 1)
		self.assertGreaterEqual(frappe.db.get_value("CSS Offline Entry", {"client_id": "t-dup-1"}, "late_minutes"), 0)
