from datetime import date

import frappe
from frappe.tests.utils import FrappeTestCase

from css_group_core.css_group_core.doctype.css_production_calendar.css_production_calendar import (
	calculate_monthly_working_days,
)


class TestCSSProductionCalendar(FrappeTestCase):
	def test_leap_year_and_optional_sundays(self):
		without_sundays = calculate_monthly_working_days("2024-02-01", "2024-02-29")
		with_sundays = calculate_monthly_working_days(
			"2024-02-01",
			"2024-02-29",
			include_sundays=True,
		)

		self.assertEqual(without_sundays[0]["calendar_days"], 29)
		self.assertEqual(without_sundays[0]["working_days"], 25)
		self.assertEqual(with_sundays[0]["working_days"], 29)

	def test_full_and_half_day_holidays(self):
		months = calculate_monthly_working_days(
			date(2024, 2, 1),
			date(2024, 2, 3),
			holidays=[
				{"holiday_date": date(2024, 2, 2), "is_half_day": 0},
				{"holiday_date": date(2024, 2, 3), "is_half_day": 1},
			],
		)

		self.assertEqual(months[0]["holiday_days"], 1.5)
		self.assertEqual(months[0]["working_days"], 1.5)

	def test_weekly_off_rows_follow_calendar_week_pattern(self):
		months = calculate_monthly_working_days(
			"2024-02-04",
			"2024-02-04",
			include_sundays=True,
			holidays=[{"holiday_date": "2024-02-04", "weekly_off": 1}],
		)

		self.assertEqual(months[0]["working_days"], 1)

	def test_invalid_period_and_duplicate_holidays_are_rejected(self):
		with self.assertRaises(ValueError):
			calculate_monthly_working_days("2024-02-02", "2024-02-01")
		with self.assertRaises(ValueError):
			calculate_monthly_working_days(
				"2024-02-01",
				"2024-02-02",
				holidays=[
					{"holiday_date": "2024-02-01"},
					{"holiday_date": "2024-02-01"},
				],
			)
