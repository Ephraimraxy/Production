"""One shift told end to end with made-up figures.

The ERPNext-owned checks (plan, Work Order, Job Card, stock entries) are switched off here because
they need a full ERPNext fixture; everything CSS adds is real: drop-down reasons, offline entry and
supervisor review, downtime totals, OEE, integrity flags, tolerance and reconciliation flags.
These figures are test data only.
"""
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core.css_group_core.doctype.css_manufacturing_run import css_manufacturing_run as run_module
from css_group_core.downtime_reasons import ensure_downtime_reasons
from css_group_core.manufacturing import build_reconciliation_exceptions
from css_group_core.offline_entry import submit_offline_entries
from css_group_core.offline_review import review_offline_entry
from css_group_core.tolerance import select_loss_tolerance

RUN = "SCEN-RUN-001"


class TestOneShiftEndToEnd(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		ensure_downtime_reasons()
		frappe.db.delete("CSS Manufacturing Run", {"run_code": RUN})
		frappe.db.delete("CSS Offline Entry", {"client_id": ["like", "scen-%"]})

	def patches(self):
		cls = run_module.CSSManufacturingRun
		return [
			patch.object(cls, "validate_work_order"), patch.object(cls, "validate_job_card"),
			patch.object(cls, "validate_stock_entries"), patch.object(cls, "validate_outputs"),
			patch.object(cls, "get_validated_rate_per_hour", return_value=60),
			# the ERPNext links (plan, Work Order, Job Card) do not exist in this story
			patch("frappe.model.document.Document._validate_mandatory"),
			patch("frappe.model.document.Document._validate_links"),
		]

	def test_shift_story(self):
		ps = self.patches()
		for p in ps:
			p.start()
		try:
			run = frappe.get_doc({
				"doctype": "CSS Manufacturing Run", "run_code": RUN, "company": "CSS Group",
				"shift_date": "2026-12-01", "actual_start": "2026-12-01 08:00:00", "actual_end": "2026-12-01 16:00:00",
				"actual_completed_qty": 400, "good_output_qty": 400, "damaged_output_qty": 0,
				"actual_operator_count": 4, "reported_at": "2026-12-01 18:00:00",
			})
			run.flags.ignore_links = True
			run.flags.ignore_mandatory = True
			run.insert()
			self.assertEqual(run.total_downtime_minutes or 0, 0)
			# 400 is an exact multiple of 50: the reviewer is warned, nothing is blocked.
			self.assertEqual(run.integrity_flag_count, 1)
			self.assertIn("ROUND_FIGURE", run.integrity_flags)

			# A supervisor types a power cut on a phone while offline; it arrives later.
			reason = frappe.db.get_value("CSS Downtime Reason", {"category": "Power", "is_enabled": 1}, "name")
			submit_offline_entries([{"client_id": "scen-dt-1", "entry_type": "Downtime",
				"entered_at": "2026-12-01 12:45:00",
				"payload": {"run": RUN, "reason": reason, "minutes": "45", "details": "grid failure"}}])
			entry = frappe.db.get_value("CSS Offline Entry", {"client_id": "scen-dt-1"}, "name")
			self.assertEqual(review_offline_entry(entry, "Applied"), "Applied")

			run.reload()
			self.assertEqual(len(run.downtime_events), 1)
			self.assertEqual(run.total_downtime_minutes, 45)
			self.assertEqual(run.downtime_events[0].cause, reason)
			# 8h window, 45 min down: availability 90.625 %; 400 of a possible 60/h * 7.25h = 435 made.
			self.assertAlmostEqual(run.availability_percent, 90.62, places=1)
			self.assertAlmostEqual(run.performance_percent, 400 / 435 * 100, places=1)
			self.assertAlmostEqual(run.quality_percent, 100, places=1)
			self.assertAlmostEqual(run.oee_percent, 0.90625 * (400 / 435) * 100, places=0)
			self.assertAlmostEqual(run.units_per_operator, 100, places=1)
		finally:
			for p in ps:
				p.stop()

		# Reconciliation: a 0.8 % unexplained gap is allowed by an approved 1 % tolerance, 2 % is not.
		tolerances = [{"name": "T1", "company": "CSS Group", "css_organizational_unit": None, "item_code": None,
			"tolerance_percent": 1, "valid_from": "2026-01-01", "valid_to": "2026-12-31"}]
		chosen = select_loss_tolerance(tolerances, None, None, "2026-12-01")
		self.assertEqual(chosen["tolerance_percent"], 1)
		def summary(percent):
			return {"unexplained_output_qty": percent * 5, "unexplained_output_percent": percent,
				"good_output_variance_qty": 0, "unclassified_finished_qty": 0, "overclassified_finished_qty": 0}
		self.assertEqual(build_reconciliation_exceptions([], summary(0.8), chosen["tolerance_percent"]), [])
		self.assertEqual(len(build_reconciliation_exceptions([], summary(2.0), chosen["tolerance_percent"])), 1)

	def test_downtime_outside_the_shift_is_refused_and_stays_pending(self):
		ps = self.patches()
		for p in ps:
			p.start()
		try:
			run = frappe.get_doc({"doctype": "CSS Manufacturing Run", "run_code": RUN, "company": "CSS Group",
				"shift_date": "2026-12-01", "actual_start": "2026-12-01 08:00:00", "actual_end": "2026-12-01 16:00:00",
				"actual_completed_qty": 100, "good_output_qty": 90, "actual_operator_count": 2})
			run.flags.ignore_links = True
			run.flags.ignore_mandatory = True
			run.insert()
			reason = frappe.db.get_value("CSS Downtime Reason", {"is_enabled": 1}, "name")
			submit_offline_entries([{"client_id": "scen-dt-2", "entry_type": "Downtime",
				"entered_at": "2026-12-01 20:00:00", "payload": {"run": RUN, "reason": reason, "minutes": "30"}}])
			entry = frappe.db.get_value("CSS Offline Entry", {"client_id": "scen-dt-2"}, "name")
			with self.assertRaises(frappe.ValidationError):
				review_offline_entry(entry, "Applied")
			self.assertEqual(frappe.db.get_value("CSS Offline Entry", entry, "status"), "Pending Review")
		finally:
			for p in ps:
				p.stop()
