from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

import frappe

from css_group_core.operational_events import (
	CSSMaintenanceEvent,
	CSSSafetyIncident,
	CSSSafetyInspection,
)
from css_group_core.operations import (
	calculate_next_maintenance,
	validate_safety_checklist,
)
from css_group_core.operational_controls import calculate_repair_duration


class TestOperationalEventCalculations(TestCase):
	def test_next_maintenance_uses_date_and_meter_thresholds(self):
		result = calculate_next_maintenance(
			datetime(2026, 12, 1).date(),
			cycle_days=30,
			meter_last=1000,
			meter_interval=250,
			meter_current=1250,
			current_date=datetime(2027, 1, 1).date(),
		)
		self.assertTrue(result["meter_due"])
		self.assertTrue(result["date_due"])
		self.assertEqual(result["next_meter"], 1250)

	def test_repair_duration_rejects_reverse_timestamps(self):
		self.assertRaises(
			ValueError,
			calculate_repair_duration,
			datetime(2026, 12, 20, 12),
			datetime(2026, 12, 20, 10),
		)

	def test_safety_checklist_requires_all_controls(self):
		self.assertTrue(validate_safety_checklist(True, True, True)["ready"])
		self.assertFalse(validate_safety_checklist(True, False, True)["ready"])


class TestOperationalEventControllers(TestCase):
	def test_safety_inspection_sets_not_ready_status(self):
		inspection = frappe.new_doc("CSS Safety Inspection")
		inspection.ppe_checked = 1
		inspection.first_aid_available = 0
		inspection.fire_extinguisher_available = 1
		inspection.validate_checklist()
		self.assertEqual(inspection.readiness_status, "Not Ready")

	def test_submitting_incident_requires_investigation_and_evidence(self):
		incident = frappe.new_doc("CSS Safety Incident")
		incident.severity = "Critical"
		incident.injury_occurred = 1
		incident.downtime_minutes = 30
		incident.source_evidence = None
		incident.docstatus = 1
		with self.assertRaises(frappe.ValidationError):
			incident.validate_investigation()

	def test_submitted_maintenance_requires_evidence_and_work_performed(self):
		event = frappe.new_doc("CSS Maintenance Event")
		event.docstatus = 1
		event.work_performed = None
		event.source_evidence = None
		with self.assertRaises(frappe.ValidationError):
			event.validate_completion()

	def test_completed_maintenance_requires_completion_timestamp(self):
		event = frappe.new_doc("CSS Maintenance Event")
		event.docstatus = 1
		event.lifecycle_status = "Completed"
		event.work_performed = "Replaced belt"
		event.source_evidence = "/files/maintenance-evidence.pdf"
		event.completed_at = None
		with self.assertRaises(frappe.ValidationError):
			event.validate_completion()

	def test_submitted_incident_requires_investigation_owner_and_due_date(self):
		incident = frappe.new_doc("CSS Safety Incident")
		incident.docstatus = 1
		incident.severity = "High"
		incident.injury_occurred = 0
		incident.downtime_minutes = 0
		incident.source_evidence = "/files/incident-evidence.pdf"
		incident.investigation_summary = "Investigating"
		incident.corrective_action = "Install guard"
		incident.investigator = None
		incident.investigation_due = None
		with self.assertRaises(frappe.ValidationError):
			incident.validate_investigation()

	def test_maintenance_asset_and_unit_must_match(self):
		event = frappe.new_doc("CSS Maintenance Event")
		event.asset = "ASSET-1"
		event.company = "COMPANY-1"
		event.css_organizational_unit = "UNIT-1"
		asset = frappe._dict(
			company="COMPANY-1",
			check_permission=lambda _permission: None,
		)
		with (
			patch("css_group_core.operational_events.frappe.get_doc", return_value=asset),
			patch(
				"css_group_core.operational_events.frappe.db.get_value",
				return_value="UNIT-2",
			),
			self.assertRaises(frappe.ValidationError),
		):
			event.validate_asset_unit()
