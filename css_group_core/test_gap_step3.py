from datetime import date, datetime
from unittest import TestCase
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core.capacity import capacity_bridge, utilisation, validate_capacity_ladder
from css_group_core.equipment import validate_equipment_code, validate_lifecycle
from css_group_core.integrity import evaluate_integrity_flags
from css_group_core.maintenance_hours import hours_status, hours_to_days, next_due_hours, run_hours
from css_group_core.safety import summarise_checklist
from css_group_core.spare_parts import watch_status
from css_group_core.substitution import check_substitution


def codes(flags):
	return {f["code"] for f in flags}


class TestIntegrity(TestCase):
	END = datetime(2026, 12, 1, 17, 0)

	def test_clean_run_has_no_flags(self):
		flags = evaluate_integrity_flags(good_qty=437, shift_date=date(2026, 12, 1), shift_end=self.END,
			reported_at=datetime(2026, 12, 1, 18, 0), actual_minutes=480, scheduled_minutes=540,
			ideal_rate_per_hour=100, previous_good_qty=300)
		self.assertEqual(flags, [])

	def test_each_flag(self):
		base = dict(good_qty=437, shift_date=date(2026, 12, 1), shift_end=self.END, reported_at=datetime(2026, 12, 1, 18, 0))
		self.assertIn("LATE_ENTRY", codes(evaluate_integrity_flags(**{**base, "reported_at": datetime(2026, 12, 3, 9, 0)})))
		self.assertIn("FUTURE_DATED", codes(evaluate_integrity_flags(**{**base, "reported_at": datetime(2026, 11, 30, 9, 0)})))
		self.assertIn("ROUND_FIGURE", codes(evaluate_integrity_flags(**{**base, "good_qty": 500})))
		self.assertIn("REPEATED_FIGURE", codes(evaluate_integrity_flags(**base, previous_good_qty=437)))
		self.assertIn("OVER_CAPACITY", codes(evaluate_integrity_flags(**base, actual_minutes=60, ideal_rate_per_hour=100)))
		self.assertIn("HOURS_EXCEED", codes(evaluate_integrity_flags(**base, actual_minutes=600, scheduled_minutes=540)))

	def test_boundaries_and_missing_data(self):
		self.assertEqual(evaluate_integrity_flags(good_qty=0), [])
		self.assertEqual(evaluate_integrity_flags(good_qty=None), [])
		# exactly at grace limit is not late
		self.assertNotIn("LATE_ENTRY", codes(evaluate_integrity_flags(good_qty=1, shift_end=self.END,
			reported_at=datetime(2026, 12, 2, 5, 0))))
		# 5% margin on capacity
		self.assertNotIn("OVER_CAPACITY", codes(evaluate_integrity_flags(good_qty=105, actual_minutes=60, ideal_rate_per_hour=100)))


class TestMaintenanceHours(TestCase):
	def test_due_and_status(self):
		self.assertEqual(next_due_hours(1000, 500), 1500)
		self.assertEqual(hours_status(1100, 1000, 500)["status"], "OK")
		self.assertEqual(hours_status(1460, 1000, 500)["status"], "Due Soon")
		self.assertEqual(hours_status(1500, 1000, 500)["status"], "Due Soon")
		self.assertEqual(hours_status(1501, 1000, 500)["status"], "Overdue")

	def test_errors_and_conversion(self):
		for args in ((1, 0), (-1, 5)):
			with self.assertRaises(ValueError):
				next_due_hours(*args)
		with self.assertRaises(ValueError):
			hours_status(900, 1000, 500)
		self.assertEqual(hours_to_days(80, 8), 10)
		self.assertIsNone(hours_to_days(80, 0))
		self.assertEqual(hours_to_days(-5, 8), 0)
		self.assertEqual(run_hours([60, 120, None]), 3.0)


class TestEquipmentCapacity(TestCase):
	def test_equipment(self):
		self.assertEqual(validate_equipment_code(" css-fm-mch-001 "), "CSS-FM-MCH-001")
		for bad in ("", "FM-1", "CSS-FM-MCH-1", None):
			with self.assertRaises(ValueError):
				validate_equipment_code(bad)
		validate_lifecycle(date(2027, 1, 1), date(2026, 1, 1), 10, 8)
		for args in ((date(2025, 1, 1), date(2026, 1, 1), 5, 3), (None, None, -1, None), (None, None, 5, 8)):
			with self.assertRaises(ValueError):
				validate_lifecycle(*args)

	def test_capacity_ladder(self):
		validate_capacity_ladder(120, 100, 80)
		validate_capacity_ladder(None, 100, None)
		for args in ((90, 100, None), (None, 100, 120), (100, None, 120), (-1, None, None)):
			with self.assertRaises(ValueError):
				validate_capacity_ladder(*args)

	def test_utilisation_and_bridge(self):
		self.assertEqual(utilisation(400, 8, 100), 50.0)
		self.assertIsNone(utilisation(400, 0, 100))
		self.assertIsNone(utilisation(400, 8, None))
		b = capacity_bridge(400, 8, 120, 100, 80, achievable_hours_per_day=6, scheduled_hours=8)
		self.assertEqual(b["vs_realistic_percent"], 62.5)
		self.assertEqual(b["hours_lost_to_power"], 2)


class TestSpareSafetySubstitution(TestCase):
	def test_spare_parts(self):
		self.assertEqual(watch_status(10, 5)["status"], "OK")
		self.assertEqual(watch_status(2, 5)["status"], "Below Minimum")
		self.assertEqual(watch_status(6, 5, 8)["status"], "Needed For Service")
		self.assertEqual(watch_status(2, 5, 0, 14, 7)["status"], "Order Now")
		self.assertEqual(watch_status(2, 5, 0, 3, 30)["shortage_qty"], 3)
		with self.assertRaises(ValueError):
			watch_status(-1, 5)

	def test_checklist(self):
		r = lambda resp, crit=False: {"response": resp, "critical": crit}  # noqa: E731
		self.assertEqual(summarise_checklist([r("Yes"), r("N/A")])["status"], "Ready")
		self.assertEqual(summarise_checklist([r("Yes"), r("No")])["status"], "Ready With Actions")
		self.assertEqual(summarise_checklist([r("Yes"), r("No", True)])["status"], "Not Ready")
		for bad in ([], [r("N/A")], [r("Maybe")]):
			with self.assertRaises(ValueError):
				summarise_checklist(bad)

	def test_substitution(self):
		ap = [{"item": "BEANS", "substitute_item": "GNC", "ratio": 1.5, "valid_from": date(2026, 1, 1), "valid_to": date(2026, 12, 31)}]
		ok = lambda *a: check_substitution(ap, *a)[0]  # noqa: E731
		self.assertTrue(ok("BEANS", "BEANS", 10, 10, "2026-06-01"))
		self.assertTrue(ok("BEANS", "GNC", 15, 10, "2026-06-01"))
		self.assertFalse(ok("BEANS", "GNC", 10, 10, "2026-06-01"))
		self.assertFalse(ok("BEANS", "GNC", 15, 10, "2027-01-01"))
		self.assertFalse(ok("BEANS", "LIMESTONE", 10, 10, "2026-06-01"))


class TestStep3Database(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_fields_exist(self):
		for dt, fn in (("Asset", "css_equipment_code"), ("Asset", "css_organizational_unit"), ("Item", "css_market_status"),
				("CSS Manufacturing Run", "integrity_flags"), ("CSS Maintenance Event", "hours_status"),
				("CSS Machine Capacity Profile", "nameplate_rate_per_hour"), ("CSS Safety Inspection", "checklist_items")):
			self.assertTrue(frappe.get_meta(dt).has_field(fn), f"{dt}.{fn}")

	def test_attendance_import_and_switch(self):
		from css_group_core.attendance_store import get_attendance, import_rms_attendance
		frappe.db.delete("CSS Attendance Record")
		res = import_rms_attendance([
			{"employee": "E1", "date": "2026-12-01", "minutes_present": 540},
			{"employee": "E1", "date": "2026-12-01", "minutes_present": 530},
			{"employee": "", "date": "2026-12-01", "minutes_present": 10},
			{"employee": "E2", "date": "2026-12-01", "minutes_present": 2000},
		])
		self.assertEqual((res["saved"], res["updated"], len(res["errors"])), (1, 1, 2))
		frappe.get_doc({"doctype": "CSS Attendance Record", "employee_ref": "E1", "attendance_date": "2026-12-01",
			"minutes_present": 400, "source": "Production App Records"}).insert()
		settings = frappe.get_doc("CSS Attendance Settings")
		settings.attendance_source = "CSS-RMS Fingerprint"
		settings.save()
		self.assertEqual(get_attendance("2026-12-01", "2026-12-01")["rows"][0]["minutes_present"], 530)
		settings.attendance_source = "Production App Records"
		settings.save()
		self.assertEqual(get_attendance("2026-12-01", "2026-12-01")["rows"][0]["minutes_present"], 400)
		settings.attendance_source = "Both (Compare)"
		settings.save()
		both = get_attendance("2026-12-01", "2026-12-01")
		self.assertEqual(both["flags"][0]["issue"], "Times differ")

	def test_offline_review(self):
		from css_group_core.offline_entry import submit_offline_entries
		from css_group_core.offline_review import review_offline_entry
		submit_offline_entries([{"client_id": "rev-1", "entry_type": "Note", "entered_at": "2026-12-01 08:00:00", "payload": {"d": "x"}}])
		name = frappe.db.get_value("CSS Offline Entry", {"client_id": "rev-1"}, "name")
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(name, "Rejected", "")
		self.assertEqual(review_offline_entry(name, "Applied", "ok"), "Applied")
		with self.assertRaises(frappe.ValidationError):
			review_offline_entry(name, "Applied")

	def test_energy_reading(self):
		doc = frappe.get_doc({"doctype": "CSS Energy Reading", "company": "CSS Group", "reading_date": "2026-12-01",
			"grid_kwh": 100, "generator_kwh": 50, "generator_litres": 20, "diesel_price_per_litre": 1000,
			"grid_tariff_per_kwh": 100, "operating_hours": 8, "good_output_qty": 75}).insert()
		self.assertEqual(doc.total_kwh, 150)
		self.assertEqual(doc.total_energy_cost, 100 * 100 + 20 * 1000)
		self.assertEqual(doc.kwh_per_output_unit, 2)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "CSS Energy Reading", "company": "CSS Group", "reading_date": "2026-12-01"}).insert()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "CSS Energy Reading", "company": "CSS Group", "reading_date": "2026-12-01", "grid_kwh": -1}).insert()

	def test_checklist_template_flows_into_inspection_logic(self):
		frappe.db.delete("CSS Safety Checklist Template", {"template_name": "T-Guards"})
		frappe.get_doc({"doctype": "CSS Safety Checklist Template", "template_name": "T-Guards", "items": [
			{"question": "Guards fitted", "is_critical": 1}, {"question": "Floor clear", "is_critical": 0}]}).insert()
		from css_group_core.operational_events import CSSSafetyInspection
		doc = frappe.new_doc("CSS Safety Inspection")
		doc.ppe_checked = doc.first_aid_available = doc.fire_extinguisher_available = 1
		doc.checklist_template = "T-Guards"
		CSSSafetyInspection.validate_checklist(doc)
		self.assertEqual(len(doc.checklist_items), 2)
		self.assertEqual(doc.readiness_status, "Ready")  # unanswered items do not decide yet
		doc.checklist_items[0].response = "No"
		doc.checklist_items[1].response = "Yes"
		CSSSafetyInspection.validate_checklist(doc)
		self.assertEqual((doc.checklist_status, doc.readiness_status), ("Not Ready", "Not Ready"))

	def test_asset_register_rules(self):
		from css_group_core.equipment import validate_asset_register
		doc = frappe._dict(css_equipment_code="bad", name="X")
		with self.assertRaises(frappe.ValidationError):
			validate_asset_register(doc)
		doc = frappe._dict(css_equipment_code="css-fm-mch-001", name="X")
		validate_asset_register(doc)
		self.assertEqual(doc.css_equipment_code, "CSS-FM-MCH-001")

	def test_substitution_approval_rules(self):
		def make(**kw):
			base = {"doctype": "CSS Substitution Approval", "company": "CSS Group", "item": "A", "substitute_item": "B",
				"ratio": 1.2, "valid_from": "2026-01-01", "valid_to": "2026-12-31", "approved_by": "Administrator",
				"source_evidence": "/files/x.pdf"}
			return frappe.get_doc({**base, **kw})
		for bad in ({"substitute_item": "A"}, {"ratio": 0}, {"valid_to": "2025-01-01"}):
			with self.assertRaises(frappe.ValidationError):
				make(**bad).validate()

	def test_run_integrity_wiring(self):
		doc = frappe.new_doc("CSS Manufacturing Run")
		doc.good_output_qty = 500
		doc.shift_date = "2026-12-01"
		doc.reported_at = "2026-12-01 20:00:00"
		doc.set_integrity_flags()
		self.assertEqual(doc.integrity_flag_count, 1)
		self.assertIn("ROUND_FIGURE", doc.integrity_flags)
		doc.good_output_qty = 437
		doc.set_integrity_flags()
		self.assertEqual((doc.integrity_flag_count, doc.integrity_flags), (0, ""))
		fresh = frappe.new_doc("CSS Manufacturing Run")
		fresh.good_output_qty = 437
		fresh.set_integrity_flags()
		self.assertTrue(fresh.reported_at)

	def test_maintenance_hours_wiring(self):
		from css_group_core.operational_events import CSSMaintenanceEvent
		doc = frappe.new_doc("CSS Maintenance Event")
		doc.meter_last, doc.meter_interval, doc.meter_current = 1000, 500, 1600
		CSSMaintenanceEvent.set_hours_due(doc)
		self.assertEqual((doc.meter_next_due, doc.hours_remaining, doc.hours_status), (1500, -100, "Overdue"))
		doc.meter_current = 900
		with self.assertRaises(frappe.ValidationError):
			CSSMaintenanceEvent.set_hours_due(doc)
		doc.meter_interval = 0
		CSSMaintenanceEvent.set_hours_due(doc)
		self.assertIsNone(doc.hours_status)

	def test_capacity_profile_ladder_message(self):
		from css_group_core.css_group_core.doctype.css_machine_capacity_profile.css_machine_capacity_profile import (
			CSSMachineCapacityProfile,
		)
		doc = frappe.new_doc("CSS Machine Capacity Profile")
		doc.validated_rate_per_hour, doc.nameplate_rate_per_hour = 100, 90
		with self.assertRaises(frappe.ValidationError):
			CSSMachineCapacityProfile.validate_ladder(doc)
		doc.nameplate_rate_per_hour, doc.achievable_hours_per_day = 120, 30
		with self.assertRaises(frappe.ValidationError):
			CSSMachineCapacityProfile.validate_ladder(doc)

	def test_spare_part_watch_computes(self):
		from css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch import (
			CSSSparePartWatch,
		)
		item = frappe.db.get_value("Item", {}, "name")
		if not item:
			self.skipTest("No Item on the site")
		doc = frappe.new_doc("CSS Spare Part Watch")
		doc.item_code, doc.minimum_qty = item, 1e9
		doc.css_organizational_unit = "TEST-UNIT"
		with patch(
			"css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.get_warehouse_names_for_unit",
			return_value=["TEST-WAREHOUSE"],
		):
			CSSSparePartWatch.validate(doc)
		self.assertGreater(doc.shortage_qty, 0)
		self.assertIn(doc.status, ("Below Minimum", "Needed For Service", "Order Now"))


class TestOverviewKpis(TestCase):
	def test_performance_rows(self):
		from css_group_core.management import build_rows
		run = frappe._dict(name="R1", planned_qty=100, actual_completed_qty=90, good_output_qty=80,
			damaged_output_qty=2, oee_percent=60, total_downtime_minutes=120, integrity_flag_count=2)
		rows = build_rows([run], [], [], [], [], [], {"Power": 90.0, "Machine": 30.0})
		perf = next(r for r in rows if r["metric"] == "Performance Summary")
		self.assertEqual((perf["average_oee_percent"], perf["downtime_hours"], perf["exceptions"]), (60, 2.0, 1))
		cats = {r["inspection_type"]: r["downtime_hours"] for r in rows if r["metric"] == "Downtime By Category"}
		self.assertEqual(cats, {"Machine": 0.5, "Power": 1.5})

	def test_no_kpi_data_is_safe(self):
		from css_group_core.management import build_rows
		run = frappe._dict(name="R1", planned_qty=100, actual_completed_qty=90, good_output_qty=80, damaged_output_qty=2)
		perf = next(r for r in build_rows([run], [], [], [], [], []) if r["metric"] == "Performance Summary")
		self.assertEqual((perf["average_oee_percent"], perf["downtime_hours"]), (0, 0.0))


class TestOfflineTime(FrappeTestCase):
	def test_utc_stamp_converted_to_site_time(self):
		from frappe.utils import convert_utc_to_system_timezone, get_datetime

		from css_group_core.offline_entry import validate_entry
		entry = {"client_id": "tz-1", "entry_type": "Note", "entered_at": "2026-12-01T08:00:00.123Z", "payload": {"d": 1}}
		expected = convert_utc_to_system_timezone(get_datetime("2026-12-01 08:00:00")).replace(tzinfo=None)
		self.assertEqual(validate_entry(entry)["entered_at"], expected)
