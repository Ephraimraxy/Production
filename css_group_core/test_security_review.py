"""Security review tests: roles, data exposure, hostile input, review integrity and unit scoping.

All names, ids and figures are made up. Users are created with exactly the roles named and removed
again; FrappeTestCase also rolls the database back after the class.
"""
import json
from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import offline_entry, offline_review
from css_group_core.attendance_store import get_attendance, import_rms_attendance
from css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch import (
	make_material_request,
)
from css_group_core.offline_entry import get_entry_choices, get_session_info, submit_offline_entries
from css_group_core.offline_review import review_offline_entry
from css_group_core.organizational_unit_admin import preview_change_impact
from css_group_core.substitution import validate_stock_entry_substitutes

PREFIX = "secrev"


def email(tag):
	return f"{PREFIX}-{tag}@example.com"


def make_user(tag, roles):
	"""Create (or reset) a test user holding exactly ``roles``."""
	name = email(tag)
	if frappe.db.exists("User", name):
		frappe.delete_doc("User", name, force=True, ignore_permissions=True)
	user = frappe.get_doc({"doctype": "User", "email": name, "first_name": "Sec" + tag, "enabled": 1,
		"send_welcome_email": 0, "user_type": "System User"})
	user.flags.no_welcome_mail = True
	user.insert(ignore_permissions=True)
	user.add_roles(*roles)
	frappe.clear_cache(user=name)
	return name


def remove_users():
	frappe.set_user("Administrator")
	for name in frappe.get_all("User", filters={"name": ["like", f"{PREFIX}-%"]}, pluck="name"):
		frappe.db.delete("CSS Organizational Unit Access", {"user": name})
		frappe.delete_doc("User", name, force=True, ignore_permissions=True)


class SecurityTestCase(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.cleanup_data()

	def tearDown(self):
		frappe.set_user("Administrator")
		self.cleanup_data()
		remove_users()

	def cleanup_data(self):
		frappe.db.delete("CSS Offline Entry", {"client_id": ["like", f"{PREFIX}-%"]})
		frappe.db.delete("CSS Attendance Record", {"employee_ref": ["like", f"{PREFIX.upper()}-%"]})
		frappe.db.delete("CSS Fitness Check", {"employee_ref": ["like", f"{PREFIX.upper()}-%"]})
		frappe.db.delete("CSS Substitution Approval", {"item": ["like", f"{PREFIX.upper()}-%"]})
		frappe.db.delete("CSS Loss Tolerance", {"owner": ["like", f"{PREFIX}-%"]})

	def as_user(self, tag, roles):
		user = make_user(tag, roles)
		frappe.set_user(user)
		return user


def good_entry(cid, **extra):
	return {"client_id": f"{PREFIX}-{cid}", "entry_type": "Note", "entered_at": "2026-12-01T08:00:00Z",
		"payload": {"text": "made up"}, **extra}


# --- who may call what -------------------------------------------------------------------------

class TestEndpointRoles(SecurityTestCase):
	def endpoints(self):
		return {
			"submit": lambda: submit_offline_entries([]),
			"choices": lambda: get_entry_choices(),
			"session": lambda: get_session_info(),
			"review": lambda: review_offline_entry("nope", "Applied"),
			"import": lambda: import_rms_attendance([]),
			"attendance": lambda: get_attendance("2026-12-01", "2026-12-02"),
			"watch_request": lambda: make_material_request(["nope"]),
			"impact": lambda: preview_change_impact("nope"),
		}

	def test_guest_can_call_nothing(self):
		frappe.set_user("Guest")
		for name, call in self.endpoints().items():
			with self.assertRaises(frappe.PermissionError, msg=name):
				call()

	def test_feed_user_can_only_import_attendance(self):
		self.as_user("feed", ["CSS Attendance Feed"])
		self.assertEqual(import_rms_attendance([])["saved"], 0)
		for name, call in self.endpoints().items():
			if name == "import":
				continue
			with self.assertRaises(frappe.PermissionError, msg=name):
				call()

	def test_feed_user_has_no_desk_access_to_other_records(self):
		self.as_user("feed2", ["CSS Attendance Feed"])
		for doctype in ("CSS Offline Entry", "CSS Fitness Check", "CSS Manufacturing Run", "CSS Organizational Unit"):
			self.assertFalse(frappe.has_permission(doctype, "read"), doctype)
		self.assertTrue(frappe.has_permission("CSS Attendance Record", "read"))

	def test_core_user_cannot_review_import_or_raise_requests(self):
		self.as_user("core", ["CSS Core User"])
		self.assertEqual(get_entry_choices()["entry_types"], list(offline_entry.ENTRY_TYPES))
		for name in ("review", "import", "watch_request", "impact"):
			with self.assertRaises(frappe.PermissionError, msg=name):
				self.endpoints()[name]()

	def test_a_user_with_no_css_role_cannot_use_the_phone_endpoints(self):
		self.as_user("none", ["Website Manager"])
		for name in ("submit", "choices", "session", "review", "import", "attendance"):
			with self.assertRaises(frappe.PermissionError, msg=name):
				self.endpoints()[name]()


# --- Fitness Check privacy ---------------------------------------------------------------------

class TestFitnessCheckPrivacy(SecurityTestCase):
	EMP = f"{PREFIX.upper()}-EMP-1"

	def make_check(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc({"doctype": "CSS Fitness Check", "employee_ref": self.EMP, "check_date": "2026-12-01",
			"fit_for_duty": "Fit", "confidential_note": "made-up private note"})
		doc.insert(ignore_permissions=True)
		return doc

	NOT_ALLOWED = ("CSS Core User", "CSS Core Manager", "CSS Safety Approver", "CSS Production Planner",
		"CSS Production Executor", "CSS Maintenance Planner", "CSS Quality Approver", "CSS Food Safety Manager")

	def test_every_other_css_role_is_blocked_everywhere(self):
		doc = self.make_check()
		for role in self.NOT_ALLOWED:
			self.as_user("fc" + role.split()[-1].lower() + role.split()[1].lower(), [role])
			self.assertFalse(frappe.has_permission("CSS Fitness Check", "read"), role)
			self.assertFalse(frappe.has_permission("CSS Fitness Check", doc=doc.name, ptype="read"), role)
			with self.assertRaises(frappe.PermissionError, msg=role):
				frappe.get_list("CSS Fitness Check", fields=["name", "confidential_note"])
			with self.assertRaises(frappe.PermissionError, msg=role):
				frappe.get_doc("CSS Fitness Check", doc.name).check_permission("read")
			with self.assertRaises(frappe.PermissionError, msg=role):
				frappe.client.get_value("CSS Fitness Check", "confidential_note", doc.name)
			with self.assertRaises(frappe.PermissionError, msg=role):
				frappe.client.get_count("CSS Fitness Check")
			with self.assertRaises(frappe.PermissionError, msg=role):
				frappe.desk.reportview.get(doctype="CSS Fitness Check", fields=["name", "employee_ref"])
			with self.assertRaises(frappe.PermissionError, msg=role):
				frappe.desk.search.search_link("CSS Fitness Check", "SECREV")

	def test_safety_officer_can_work_with_checks(self):
		doc = self.make_check()
		self.as_user("officer", ["CSS Safety Officer"])
		self.assertTrue(frappe.has_permission("CSS Fitness Check", "read", doc=doc.name))
		self.assertIn(doc.name, frappe.get_list("CSS Fitness Check", pluck="name"))

	def test_system_manager_can_read_but_not_change_or_create(self):
		doc = self.make_check()
		self.as_user("sysmgr", ["System Manager"])
		self.assertTrue(frappe.has_permission("CSS Fitness Check", "read", doc=doc.name))
		for ptype in ("write", "create", "delete", "submit"):
			self.assertFalse(frappe.has_permission("CSS Fitness Check", ptype), ptype)

	def test_the_check_is_not_exposed_through_other_documents_or_reports(self):
		"""Nothing in the app reads fitness checks on someone else's behalf."""
		import pathlib

		root = pathlib.Path(__file__).parent
		allowed = {"css_fitness_check"}
		for path in list(root.rglob("*.py")) + list(root.rglob("*.json")) + list(root.rglob("*.js")):
			if path.name == pathlib.Path(__file__).name or path.parent.name in allowed:
				continue
			text = path.read_text(errors="ignore")
			if "workspace" in path.parts:
				continue  # a shortcut only; opening it still needs the permission above
			self.assertNotIn("Fitness Check", text, str(path))
			self.assertNotIn("confidential_note", text, str(path))


# --- Offline entry: input hardening --------------------------------------------------------------

class TestOfflineSubmission(SecurityTestCase):
	def setUp(self):
		super().setUp()
		self.as_user("sub", ["CSS Core User"])

	def submit(self, entries):
		return submit_offline_entries(entries if isinstance(entries, str) else json.dumps(entries))

	def test_rows_that_are_not_objects_are_reported_not_crashed(self):
		results = self.submit([None, 5, "text", [1], good_entry("ok1")])
		self.assertEqual([r["status"] for r in results], ["error"] * 4 + ["saved"])

	def test_malformed_json_gives_a_plain_error(self):
		for bad in ("{not json", "[" * 100000, "null", "5", '"x"'):
			with self.assertRaises(frappe.ValidationError, msg=bad[:10]):
				submit_offline_entries(bad)

	def test_oversized_batch_and_oversized_values_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			submit_offline_entries([good_entry(str(i)) for i in range(offline_entry.MAX_BATCH + 1)])
		huge = good_entry("huge", payload={"text": "x" * 2_000_000})
		self.assertEqual(self.submit([huge])[0]["status"], "error")
		long_id = good_entry("y" * 101)
		self.assertEqual(self.submit([long_id])[0]["status"], "error")

	def test_deeply_nested_payload_is_refused_or_stored_safely(self):
		nested = {"a": 1}
		for _ in range(500):
			nested = {"a": nested}
		self.assertEqual(self.submit([good_entry("deep", payload=nested)])[0]["status"], "error")

	def test_client_id_must_be_a_plain_token(self):
		for cid in ("<script>alert(1)</script>", "a b", "a\nb", "x'; DROP TABLE tabUser;--", "\u202eevil", "a/../b"):
			entry = good_entry("x")
			entry["client_id"] = cid
			self.assertEqual(self.submit([entry])[0]["status"], "error", cid)
		entry = good_entry("x")
		entry["client_id"] = f"{PREFIX}-3f2b9c1e-0a1b-4c2d-8e3f-123456789abc"
		self.assertEqual(self.submit([entry])[0]["status"], "saved")

	def test_bad_dates_and_types_are_errors(self):
		for bad in (None, "", "garbage", "9999999-01-01", "2026-13-45T00:00:00Z", {"a": 1}, [1], float("nan")):
			entry = good_entry("d")
			entry["entered_at"] = bad
			self.assertEqual(self.submit([entry])[0]["status"], "error", repr(bad))
		for bad in ("Output; DROP", ["Note"], {"x": 1}, None, 5):
			entry = good_entry("t")
			entry["entry_type"] = bad
			self.assertEqual(self.submit([entry])[0]["status"], "error", repr(bad))

	def test_client_supplied_fields_cannot_set_status_or_owner(self):
		entry = good_entry("mass", status="Applied", owner="Administrator", received_at="2000-01-01 00:00:00",
			late_minutes=0, applied_reference="CSS Manufacturing Run X", review_note="trusted", docstatus=1)
		self.assertEqual(self.submit([entry])[0]["status"], "saved")
		doc = frappe.get_doc("CSS Offline Entry", {"client_id": entry["client_id"]})
		self.assertEqual(doc.status, "Pending Review")
		self.assertEqual(doc.owner, frappe.session.user)
		self.assertFalse(doc.applied_reference)
		self.assertFalse(doc.review_note)
		self.assertEqual(doc.docstatus, 0)
		self.assertGreater(doc.received_at.year, 2020)

	def test_markup_in_the_payload_is_stored_as_text_only(self):
		entry = good_entry("xss", payload={"text": "<img src=x onerror=alert(1)>"})
		self.assertEqual(self.submit([entry])[0]["status"], "saved")
		doc = frappe.get_doc("CSS Offline Entry", {"client_id": entry["client_id"]})
		self.assertEqual(json.loads(doc.payload)["text"], "<img src=x onerror=alert(1)>")  # stored as data; the form shows Code fields as text

	def test_duplicate_is_reported_and_a_lost_race_does_not_crash_the_batch(self):
		self.assertEqual(self.submit([good_entry("dup")])[0]["status"], "saved")
		self.assertEqual(self.submit([good_entry("dup")])[0]["status"], "duplicate")
		# The other request inserted between our check and our insert: the database refuses the second row.
		with patch.object(offline_entry.frappe.db, "exists", return_value=False):
			results = self.submit([good_entry("dup"), good_entry("after-race")])
		self.assertEqual([r["status"] for r in results], ["duplicate", "saved"])

	def test_one_user_cannot_see_whether_another_users_id_exists_in_a_confusing_way(self):
		"""A repeated id from another phone is reported as a duplicate, never overwriting the first entry."""
		self.assertEqual(self.submit([good_entry("shared")])[0]["status"], "saved")
		first = frappe.get_doc("CSS Offline Entry", {"client_id": f"{PREFIX}-shared"})
		self.as_user("sub2", ["CSS Core User"])
		other = good_entry("shared", payload={"text": "different"})
		self.assertEqual(self.submit([other])[0]["status"], "duplicate")
		self.assertEqual(json.loads(frappe.get_doc("CSS Offline Entry", first.name).payload)["text"], "made up")


class TestOfflineEntryExposure(SecurityTestCase):
	def test_a_core_user_cannot_create_a_pre_approved_entry_or_edit_one_directly(self):
		self.as_user("direct", ["CSS Core User"])
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "CSS Offline Entry", "client_id": f"{PREFIX}-direct", "entry_type": "Note",
				"entered_at": "2026-12-01 08:00:00", "payload": "{}", "status": "Applied"}).insert()

	def test_a_core_user_only_sees_their_own_entries(self):
		first = self.as_user("own1", ["CSS Core User"])
		submit_offline_entries([good_entry("own1")])
		self.as_user("own2", ["CSS Core User"])
		submit_offline_entries([good_entry("own2")])
		names = frappe.get_list("CSS Offline Entry", filters={"client_id": ["like", f"{PREFIX}-%"]}, pluck="client_id")
		self.assertEqual(names, [f"{PREFIX}-own2"], first)

	def test_a_core_user_cannot_change_an_entry_after_sending_it(self):
		self.as_user("edit", ["CSS Core User"])
		submit_offline_entries([good_entry("edit")])
		doc = frappe.get_doc("CSS Offline Entry", {"client_id": f"{PREFIX}-edit"})
		doc.payload = json.dumps({"text": "changed after sending"})
		with self.assertRaises(frappe.PermissionError):
			doc.save()


# --- Attendance import -------------------------------------------------------------------------

class TestAttendanceImport(SecurityTestCase):
	EMP = f"{PREFIX.upper()}-EMP-9"

	def setUp(self):
		super().setUp()
		self.as_user("feedimp", ["CSS Attendance Feed"])

	def row(self, **kw):
		return {"employee": self.EMP, "date": "2026-12-01", "minutes_present": 480, **kw}

	def test_good_row_saves_then_updates(self):
		self.assertEqual(import_rms_attendance([self.row()])["saved"], 1)
		result = import_rms_attendance(json.dumps([self.row(minutes_present=300)]))
		self.assertEqual((result["saved"], result["updated"]), (0, 1))

	def test_bad_numbers_are_rejected_row_by_row(self):
		bad = [float("nan"), float("inf"), float("-inf"), -1, 1441, "abc", None, "", [], {}, "1e999"]
		result = import_rms_attendance([self.row(minutes_present=m) for m in bad] + [self.row()])
		self.assertEqual(result["saved"], 1, result["errors"])
		self.assertEqual(len(result["errors"]), len(bad))
		stored = frappe.get_all("CSS Attendance Record", filters={"employee_ref": self.EMP}, fields=["minutes_present"])
		self.assertEqual([r.minutes_present for r in stored], [480])

	def test_bad_dates_and_employees_are_rejected_row_by_row(self):
		rows = [self.row(date="not a date"), self.row(date=None), self.row(date="2026-02-31"), self.row(date="99999-01-01"),
			self.row(employee=""), self.row(employee="   "), self.row(employee="E" * 5000), {"employee": self.EMP},
			None, 7, "text", [1, 2], self.row()]
		result = import_rms_attendance(rows)
		self.assertEqual(result["saved"], 1, result["errors"])
		self.assertEqual(len(result["errors"]), len(rows) - 1)

	def test_errors_do_not_echo_huge_input_back(self):
		result = import_rms_attendance([self.row(employee="E" * 100000)])
		self.assertLess(len(json.dumps(result)), 5000)

	def test_malformed_and_oversized_batches(self):
		for bad in ("{not json", "[" * 100000, "null", '"x"', 5):
			with self.assertRaises(frappe.ValidationError, msg=str(bad)[:10]):
				import_rms_attendance(bad)
		with self.assertRaises(frappe.ValidationError):
			import_rms_attendance([self.row()] * 2001)

	def test_the_feed_cannot_write_into_the_app_source_or_other_doctypes(self):
		import_rms_attendance([self.row(source="Production App Records")])
		self.assertEqual(frappe.db.count("CSS Attendance Record", {"employee_ref": self.EMP, "source": "Production App Records"}), 0)


# --- Reviewing offline entries -------------------------------------------------------------------

class TestOfflineReview(SecurityTestCase):
	def make_entry(self, cid, entry_type, payload):
		return frappe.get_doc({"doctype": "CSS Offline Entry", "client_id": f"{PREFIX}-{cid}", "entry_type": entry_type,
			"entered_at": "2026-12-01 10:00:00", "received_at": "2026-12-01 10:30:00", "late_minutes": 30,
			"payload": json.dumps(payload)}).insert(ignore_permissions=True).name

	def test_a_finished_entry_cannot_be_reviewed_again(self):
		self.as_user("rev", ["CSS Core Manager"])
		name = self.make_entry("again", "Note", {"text": "made up"})
		self.assertEqual(review_offline_entry(name, "Applied"), "Applied")
		for action in ("Applied", "Rejected"):
			with self.assertRaises(frappe.ValidationError):
				review_offline_entry(name, action, "second look")
		name2 = self.make_entry("again2", "Note", {"text": "made up"})
		self.assertEqual(review_offline_entry(name2, "Rejected", "not needed"), "Rejected")
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(name2, "Applied")

	def test_unknown_action_and_blank_reason_are_refused(self):
		self.as_user("rev2", ["CSS Core Manager"])
		name = self.make_entry("act", "Note", {"text": "made up"})
		for action in ("applied", "Pending Review", "", None, "Applied; DROP"):
			with self.assertRaises(frappe.ValidationError, msg=str(action)):
				review_offline_entry(name, action)
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(name, "Rejected", "   ")
		self.assertEqual(frappe.db.get_value("CSS Offline Entry", name, "status"), "Pending Review")

	def test_a_missing_entry_gives_a_normal_error(self):
		self.as_user("rev3", ["CSS Core Manager"])
		with self.assertRaises(frappe.DoesNotExistError):
			review_offline_entry(f"{PREFIX}-no-such-entry", "Applied")

	def test_nonsense_payload_values_are_refused_not_crashed(self):
		self.as_user("rev4", ["CSS Core Manager"])
		cases = [
			("Downtime", {"run": "X", "reason": "R", "minutes": float("inf")}),
			("Downtime", {"run": "X", "reason": "R", "minutes": float("nan")}),
			("Downtime", {"run": "X", "reason": "R", "minutes": 1e308}),
			("Downtime", {"run": "X", "reason": "R", "minutes": 100000}),
			("Downtime", {"run": 5, "reason": ["a"], "minutes": 5}),
			("Downtime", {"run": {"a": 1}, "reason": "R", "minutes": 5}),
			("Attendance", {"employee": True, "minutes": 60}),
			("Attendance", {"employee": ["a"], "minutes": 60}),
			("Attendance", {"employee": "E", "minutes": float("nan")}),
			("Attendance", {"employee": "E", "minutes": 60, "date": "garbage"}),
			("Attendance", {"employee": "E" * 5000, "minutes": 60}),
		]
		for index, (kind, payload) in enumerate(cases):
			name = self.make_entry(f"bad{index}", kind, payload)
			with self.assertRaises(frappe.ValidationError, msg=str(payload)[:60]):
				review_offline_entry(name, "Applied")
			self.assertEqual(frappe.db.get_value("CSS Offline Entry", name, "status"), "Pending Review")

	def test_a_malformed_stored_payload_is_refused_not_crashed(self):
		self.as_user("rev5", ["CSS Core Manager"])
		name = self.make_entry("junk", "Downtime", {"run": "X"})
		frappe.db.set_value("CSS Offline Entry", name, "payload", "[1, 2")
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(name, "Applied")

	def test_attendance_applied_by_review_is_written_once_with_the_app_source(self):
		self.as_user("rev6", ["CSS Core Manager"])
		emp = f"{PREFIX.upper()}-EMP-5"
		name = self.make_entry("att", "Attendance", {"employee": emp, "minutes": 420, "date": "2026-12-01"})
		review_offline_entry(name, "Applied")
		rows = frappe.get_all("CSS Attendance Record", filters={"employee_ref": emp}, fields=["source", "minutes_present"])
		self.assertEqual([(r.source, r.minutes_present) for r in rows], [("Production App Records", 420)])

	def test_a_submitted_run_is_not_changed_by_applying_downtime(self):
		run = frappe._dict(docstatus=1, doctype="CSS Manufacturing Run", name="SECREV-RUN")
		entry = frappe._dict(entered_at="2026-12-01 10:00:00", client_id="x")
		with patch.object(frappe.db, "exists", return_value=True), patch.object(frappe, "get_doc", return_value=run):
			with self.assertRaises(ValueError):
				offline_review.apply_downtime(entry, {"run": "SECREV-RUN", "reason": "R", "minutes": 5})


# --- Maker-checker ---------------------------------------------------------------------------------

class TestMakerChecker(SecurityTestCase):
	def approval(self, owner, approver):
		frappe.set_user(owner)
		doc = frappe.get_doc({"doctype": "CSS Substitution Approval", "company": "CSS Group", "item": "SECREV-A",
			"substitute_item": "SECREV-B", "ratio": 1, "valid_from": "2026-01-01", "valid_to": "2026-12-31",
			"approved_by": approver})
		doc.flags.ignore_links = True
		doc.flags.ignore_mandatory = True
		return doc

	def test_preparer_cannot_approve_their_own_substitution(self):
		maker = make_user("maker", ["CSS Core Manager"])
		doc = self.approval(maker, maker)
		doc.insert()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()

	def test_substitution_needs_a_named_approver(self):
		maker = make_user("maker2", ["CSS Core Manager"])
		doc = self.approval(maker, None)
		doc.insert()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()

	def test_preparer_cannot_submit_their_own_record_by_naming_someone_else(self):
		maker = make_user("maker3", ["CSS Core Manager"])
		other = make_user("approver3", ["CSS Core Manager"])
		doc = self.approval(maker, other)
		doc.insert()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()  # still the preparer submitting

	def test_a_second_person_can_approve(self):
		maker = make_user("maker5", ["CSS Core Manager"])
		approver = make_user("approver5", ["CSS Core Manager"])
		doc = self.approval(maker, approver)
		doc.insert()
		frappe.set_user(approver)
		doc = frappe.get_doc("CSS Substitution Approval", doc.name)
		doc.flags.ignore_links = True
		doc.flags.ignore_mandatory = True
		doc.submit()
		self.assertEqual(doc.docstatus, 1)

	def test_loss_tolerance_needs_a_second_person(self):
		maker = make_user("maker4", ["CSS Core Manager"])
		other = make_user("approver4", ["CSS Core Manager"])
		frappe.set_user(maker)
		doc = frappe.get_doc({"doctype": "CSS Loss Tolerance", "company": "CSS Group", "tolerance_percent": 1,
			"valid_from": "2026-01-01", "valid_to": "2026-01-31", "is_active": 1, "approved_by": maker})
		doc.flags.ignore_links = True
		doc.flags.ignore_mandatory = True
		doc.insert()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()
		doc = frappe.get_doc("CSS Loss Tolerance", doc.name)
		doc.flags.ignore_links = True
		doc.flags.ignore_mandatory = True
		doc.approved_by = other
		doc.save()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()  # naming a colleague is not enough while the preparer is the one submitting


# --- Stock Entry substitution hook -------------------------------------------------------------------

class FakeEntry:
	def __init__(self, values):
		self.__dict__.update(values)

	def get(self, name, default=None):
		return self.__dict__.get(name, default)


class TestSubstituteHookEdges(FrappeTestCase):
	APPROVALS = ({"item": "BEANS", "substitute_item": "GNC", "ratio": 1.5, "valid_from": date(2026, 1, 1),
		"valid_to": date(2026, 12, 31)},)

	def entry(self, rows, purpose="Material Transfer for Manufacture", **kw):
		doc = FakeEntry({"purpose": purpose, "work_order": "WO-1", "is_return": 0, "company": "CSS Group",
			"posting_date": "2026-06-01", **kw})
		doc.items = [frappe._dict(row) for row in rows]
		return doc

	def check(self, doc, planned=("BEANS",), approvals=()):
		def fake(doctype, **kwargs):
			if doctype == "Work Order Item":
				return [frappe._dict(item_code=i) for i in planned]
			return [frappe._dict(**a) for a in approvals]

		with patch("frappe.get_all", side_effect=fake):
			validate_stock_entry_substitutes(doc)

	def test_case_and_space_variants_never_slip_through(self):
		for variant in ("beans-x", "BEANS ", " BEANS", "Beans\u200b", "\uff22EANS", "BEANS\n"):
			if variant.strip().upper() == "BEANS":
				# looks planned to a person, so it must not pass as an unapproved different item
				pass
			with self.assertRaises(frappe.ValidationError, msg=repr(variant)):
				self.check(self.entry([{"item_code": variant, "s_warehouse": "Store"}]))

	def test_unapproved_item_in_a_row_without_a_source_warehouse_is_still_checked(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(self.entry([{"item_code": "GNC", "s_warehouse": None, "t_warehouse": "WIP"}]))

	def test_finished_goods_and_scrap_rows_are_not_treated_as_issued_materials(self):
		self.check(self.entry([{"item_code": "BEANS", "s_warehouse": "Store"},
			{"item_code": "FINISHED-X", "t_warehouse": "FG", "is_finished_item": 1}]))
		self.check(self.entry([{"item_code": "SCRAP-X", "t_warehouse": "FG", "is_scrap_item": 1}]))

	def test_a_work_order_with_no_listed_materials_does_not_open_the_door(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(self.entry([{"item_code": "GNC", "s_warehouse": "Store"}]), planned=())

	def test_approval_for_a_different_planned_item_does_not_cover_this_work_order(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(self.entry([{"item_code": "GNC", "s_warehouse": "Store"}]), planned=("SALT",), approvals=self.APPROVALS)

	def test_approval_outside_its_dates_is_not_accepted(self):
		with self.assertRaises(frappe.ValidationError):
			self.check(self.entry([{"item_code": "GNC", "s_warehouse": "Store"}], posting_date="2027-01-01"), approvals=self.APPROVALS)

	def test_each_unapproved_row_is_caught_even_when_another_is_approved(self):
		rows = [{"item_code": "GNC", "s_warehouse": "Store"}, {"item_code": "WEEDS", "s_warehouse": "Store"}]
		with self.assertRaises(frappe.ValidationError):
			self.check(self.entry(rows), approvals=self.APPROVALS)


# --- Unit scoping ----------------------------------------------------------------------------------

class TestUnitScoping(SecurityTestCase):
	"""Two units of the made-up group; a user with access to unit A only must not reach unit B."""

	def setUp(self):
		super().setUp()
		self.company = frappe.db.get_value("Company", {"company_name": "CSS Group"}, "name")
		self.unit_a = self.make_unit("SECREV-UA")
		self.unit_b = self.make_unit("SECREV-UB")
		self.user = make_user("scoped", ["CSS Core Manager", "CSS Maintenance Planner"])
		frappe.get_doc({"doctype": "CSS Organizational Unit Access", "user": self.user,
			"css_organizational_unit": self.unit_a}).insert(ignore_permissions=True)
		frappe.clear_cache(user=self.user)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.delete("CSS Energy Reading", {"css_organizational_unit": ["like", "SECREV-%"]})
		frappe.db.delete("CSS Organizational Unit Access", {"css_organizational_unit": ["like", "SECREV-%"]})
		frappe.db.delete("CSS Organizational Unit", {"name": ["like", "SECREV-%"]})
		super().tearDown()

	def make_unit(self, code):
		unit = frappe.get_doc({"doctype": "CSS Organizational Unit", "unit_code": code, "unit_name": code,
			"unit_type": "Production Unit", "company": self.company, "is_active": 1})
		unit.flags.ignore_validate = True
		unit.insert(ignore_permissions=True)
		return unit.name

	def reading(self, unit, **kw):
		return frappe.get_doc({"doctype": "CSS Energy Reading", "company": self.company, "css_organizational_unit": unit,
			"reading_date": "2026-12-01", "grid_kwh": 10, **kw})

	def test_user_can_record_in_their_unit_but_not_in_another(self):
		frappe.set_user(self.user)
		self.assertTrue(self.reading(self.unit_a).insert().name)
		with self.assertRaises(frappe.PermissionError):
			self.reading(self.unit_b).insert()

	def test_user_cannot_read_or_list_another_units_readings(self):
		frappe.set_user("Administrator")
		mine = self.reading(self.unit_a).insert().name
		theirs = self.reading(self.unit_b).insert().name
		frappe.set_user(self.user)
		names = frappe.get_list("CSS Energy Reading", filters={"css_organizational_unit": ["like", "SECREV-%"]}, pluck="name")
		self.assertEqual(names, [mine])
		self.assertFalse(frappe.has_permission("CSS Energy Reading", "read", doc=theirs))
		self.assertFalse(frappe.client.get_value("CSS Energy Reading", "total_kwh", {"name": theirs}))

	def test_user_cannot_move_a_reading_to_another_unit(self):
		frappe.set_user(self.user)
		doc = self.reading(self.unit_a).insert()
		doc.css_organizational_unit = self.unit_b
		with self.assertRaises(frappe.PermissionError):
			doc.save()

	def test_a_reading_without_a_unit_is_refused_for_a_scoped_user(self):
		frappe.set_user(self.user)
		with self.assertRaises(frappe.PermissionError):
			self.reading(None).insert()

	def test_unit_on_another_company_is_refused(self):
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.ValidationError):
			self.reading(self.unit_a, company="_Test Company").insert()

	def test_odd_numbers_in_a_reading_are_refused(self):
		frappe.set_user("Administrator")
		for field in ("grid_kwh", "generator_kwh", "operating_hours", "good_output_qty"):
			for bad in (-1, float("inf"), float("nan")):
				with self.assertRaises((frappe.ValidationError, ValueError), msg=f"{field}={bad}"):
					self.reading(self.unit_a, **{field: bad}).insert()

	def test_spare_part_watch_cannot_be_created_in_another_unit_or_requested_across_units(self):
		frappe.set_user("Administrator")
		warehouse = frappe.db.get_value("Warehouse", {"company": self.company, "is_group": 0}, "name")
		frappe.db.set_value("Warehouse", warehouse, "css_organizational_unit", self.unit_b)
		item = frappe.db.get_value("Item", {}, "name")
		asset = frappe.db.get_value("Asset", {}, "name")
		watch = frappe.get_doc({"doctype": "CSS Spare Part Watch", "css_organizational_unit": self.unit_b, "asset": asset,
			"item_code": item, "warehouse": warehouse, "minimum_qty": 5})
		watch.flags.ignore_links = True
		watch.flags.ignore_mandatory = True
		watch.insert()
		frappe.set_user(self.user)
		self.assertNotIn(watch.name, frappe.get_list("CSS Spare Part Watch", pluck="name"))
		with self.assertRaises(frappe.PermissionError):
			make_material_request([watch.name])
		other = frappe.get_doc({"doctype": "CSS Spare Part Watch", "css_organizational_unit": self.unit_b, "asset": asset,
			"item_code": item, "warehouse": warehouse, "minimum_qty": 5})
		other.flags.ignore_links = True
		other.flags.ignore_mandatory = True
		with self.assertRaises(frappe.PermissionError):
			other.insert()
