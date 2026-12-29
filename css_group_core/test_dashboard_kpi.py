"""Management Dashboard figures: pure calculations first, then the permission-checked server call."""
import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core import dashboard_kpi as k


def run(name, day, unit="U1", oee=80, rate=10, good=100, down=60, flags=0, text=""):
	return {"name": name, "shift_date": day, "css_organizational_unit": unit, "oee_percent": oee, "ideal_rate_per_hour": rate,
		"good_output_qty": good, "total_downtime_minutes": down, "integrity_flag_count": flags, "integrity_flags": text}


def recon(name, unit="U1", theo=1000, unexplained=10, pct=1.0, tol=2.0):
	return {"name": name, "css_organizational_unit": unit, "theoretical_output_qty": theo,
		"unexplained_output_qty": unexplained, "unexplained_output_percent": pct, "applied_tolerance_percent": tol}


class TestDashboardFigures(FrappeTestCase):
	def test_headline_ignores_runs_with_no_rate_and_counts_everything_else(self):
		runs = [run("A", "2030-01-01", oee=80), run("B", "2030-01-02", oee=60, down=120, flags=2, text="x"),
			run("C", "2030-01-03", oee=0, rate=0)]
		h = k.headline(runs, [recon("R1", pct=3, unexplained=30), recon("R2")], [], "2030-01-10")
		self.assertEqual(h["runs"], 3)
		self.assertEqual(h["average_oee"], 70.0)  # the run with no validated rate is left out, not counted as zero
		self.assertEqual(h["good_output"], 300)
		self.assertEqual(h["downtime_hours"], 4.0)
		self.assertEqual(h["flagged_runs"], 1)
		self.assertEqual(h["over_tolerance"], 1)
		self.assertEqual(h["unexplained_loss_percent"], 2.0)

	def test_empty_period_gives_unknowns_not_zeros_or_errors(self):
		h = k.headline([], [], [], "2030-01-10")
		self.assertEqual((h["runs"], h["average_oee"], h["unexplained_loss_percent"]), (0, None, None))

	def test_change_direction_and_whether_it_is_good(self):
		self.assertEqual(k.change(80, 70), {"direction": "up", "delta": 10, "good": True})
		self.assertFalse(k.change(5, 2, lower_is_better=True)["good"])
		self.assertTrue(k.change(2, 5, lower_is_better=True)["good"])
		self.assertEqual(k.change(None, 5)["direction"], "none")
		self.assertEqual(k.change(5, 5)["direction"], "flat")

	def test_previous_period_is_the_same_length_just_before(self):
		self.assertEqual(k.previous_period("2030-01-11", "2030-01-20"), (k._to_date("2030-01-01"), k._to_date("2030-01-10")))

	def test_trend_keeps_empty_days_and_switches_to_weeks_for_long_periods(self):
		daily = k.trend([run("A", "2030-01-01"), run("B", "2030-01-03", oee=60)], "2030-01-01", "2030-01-05")
		self.assertEqual(daily["granularity"], "day")
		self.assertEqual([p["runs"] for p in daily["points"]], [1, 0, 1, 0, 0])
		self.assertIsNone(daily["points"][1]["average_oee"])
		weekly = k.trend([run("A", "2030-01-01"), run("B", "2030-01-09")], "2030-01-01", "2030-02-10")
		self.assertEqual(weekly["granularity"], "week")
		self.assertEqual(sum(p["runs"] for p in weekly["points"]), 2)

	def test_units_side_by_side_worst_first(self):
		rows = k.by_unit([run("A", "2030-01-01", "U1", oee=90), run("B", "2030-01-01", "U2", oee=50)],
			[recon("R", "U2", pct=5, unexplained=50)], ["U1", "U2", "U3"])
		self.assertEqual([r["unit"] for r in rows], ["U2", "U1"])  # U3 has nothing, so it is not listed
		self.assertEqual(rows[0]["over_tolerance"], 1)

	def test_exceptions_are_ranked_and_each_one_names_a_record(self):
		runs = [run("RUN-1", "2030-01-02", flags=1, text="Output above capacity")]
		recs = [recon("REC-1", pct=4, tol=2)]
		events = [{"name": "MNT-1", "css_organizational_unit": "U1", "lifecycle_status": "Open", "next_service_date": "2030-01-01"},
			{"name": "MNT-2", "css_organizational_unit": "U1", "lifecycle_status": "Completed", "next_service_date": "2020-01-01"}]
		out = k.exceptions(runs, recs, events, "2030-01-10")
		self.assertEqual([i["name"] for i in out["items"]], ["REC-1", "RUN-1", "MNT-1"])
		self.assertEqual(out["items"][1]["detail"], "Output above capacity")
		self.assertEqual(out["total"], 3)


class TestDashboardServer(FrappeTestCase):
	def test_a_user_without_run_access_is_refused_and_an_admin_gets_the_full_shape(self):
		from css_group_core.management_dashboard import get_dashboard
		from css_group_core.test_security_review import make_user, remove_users

		if not frappe.db.exists("Company", "CSS Group"):
			self.skipTest("needs the CSS Group company")
		try:
			frappe.set_user(make_user("dashnone", ["CSS Production Planner"]))
			with self.assertRaises(frappe.PermissionError):
				get_dashboard("CSS Group")
			frappe.set_user("Administrator")
			data = get_dashboard("CSS Group", "2030-01-01", "2030-01-31")
			for key in ("headline", "changes", "trend", "units", "exceptions", "definitions", "previous"):
				self.assertIn(key, data)
			self.assertEqual(data["headline"]["runs"], 0)
			from css_group_core import management_dashboard as md
			# the reconciliation query only runs when there are runs, so run it directly to prove its field names
			self.assertEqual(md._reconciliations("CSS Group", ["nope"], ["no-such-run"]), [])
			with self.assertRaises(frappe.ValidationError):
				get_dashboard("CSS Group", "2030-02-01", "2030-01-01")
			with self.assertRaises(frappe.ValidationError):
				get_dashboard("CSS Group", "2020-01-01", "2030-01-01")
		finally:
			frappe.set_user("Administrator")
			remove_users()
			frappe.db.rollback()
