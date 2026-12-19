from calendar import monthrange
from datetime import date, timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


def calculate_monthly_working_days(start_date, end_date, include_sundays=False, holidays=()):
	start_date = getdate(start_date)
	end_date = getdate(end_date)
	if start_date > end_date:
		raise ValueError("To Date cannot be before From Date.")

	holiday_by_date = {}
	seen_holiday_dates = set()
	for holiday in holidays:
		holiday_date = getdate(holiday["holiday_date"])
		if holiday_date in seen_holiday_dates:
			raise ValueError(f"Holiday date {holiday_date} is duplicated.")
		seen_holiday_dates.add(holiday_date)
		if not holiday.get("weekly_off"):
			holiday_by_date[holiday_date] = bool(holiday.get("is_half_day"))

	months = []
	cursor = date(start_date.year, start_date.month, 1)
	while cursor <= end_date:
		month_end = date(cursor.year, cursor.month, monthrange(cursor.year, cursor.month)[1])
		period_start = max(start_date, cursor)
		period_end = min(end_date, month_end)
		working_days = 0.0
		holiday_days = 0.0

		for offset in range((period_end - period_start).days + 1):
			day = period_start + timedelta(days=offset)
			if day.weekday() == 6 and not include_sundays:
				continue

			half_day_holiday = holiday_by_date.get(day)
			if day in holiday_by_date and not half_day_holiday:
				holiday_days += 1
				continue
			if half_day_holiday:
				holiday_days += 0.5
				working_days += 0.5
				continue
			working_days += 1

		months.append(
			{
				"period": f"{cursor.year}-{cursor.month:02d}",
				"period_start": period_start,
				"period_end": period_end,
				"calendar_days": (period_end - period_start).days + 1,
				"holiday_days": holiday_days,
				"working_days": working_days,
			}
		)
		cursor = month_end + timedelta(days=1)

	return months


class CSSProductionCalendar(Document):
	def validate(self):
		self.validate_calendar_code()
		self.validate_dates()
		self.validate_holiday_list()
		self.rebuild_monthly_breakdown()

	def validate_calendar_code(self):
		if not self.calendar_code:
			frappe.throw(_("Calendar Code is required."))
		if self.get_doc_before_save() and self.has_value_changed("calendar_code"):
			frappe.throw(_("Calendar Code cannot be changed after creation."))

	def validate_dates(self):
		if not self.from_date or not self.to_date:
			frappe.throw(_("From Date and To Date are required."))
		if getdate(self.from_date) > getdate(self.to_date):
			frappe.throw(_("To Date cannot be before From Date."))

	def validate_holiday_list(self):
		if not self.holiday_list:
			return

		holiday_list = frappe.get_doc("Holiday List", self.holiday_list)
		if (
			getdate(self.from_date) < getdate(holiday_list.from_date)
			or getdate(self.to_date) > getdate(holiday_list.to_date)
		):
			frappe.throw(_("The ERPNext Holiday List must cover the complete calendar period."))

	def rebuild_monthly_breakdown(self):
		holidays = []
		if self.holiday_list:
			holiday_list = frappe.get_doc("Holiday List", self.holiday_list)
			holidays = [
				{
					"holiday_date": row.holiday_date,
					"is_half_day": row.is_half_day,
					"weekly_off": row.weekly_off,
				}
				for row in holiday_list.holidays
			]

		try:
			months = calculate_monthly_working_days(
				self.from_date,
				self.to_date,
				include_sundays=bool(self.include_sundays),
				holidays=holidays,
			)
		except ValueError as error:
			frappe.throw(_(str(error)))

		self.set("monthly_breakdown", [])
		for month in months:
			self.append("monthly_breakdown", month)

		self.total_calendar_days = sum(month["calendar_days"] for month in months)
		self.total_holiday_days = sum(month["holiday_days"] for month in months)
		self.total_working_days = sum(month["working_days"] for month in months)


@frappe.whitelist()
def get_monthly_working_days(calendar_name):
	calendar = frappe.get_doc("CSS Production Calendar", calendar_name)
	calendar.check_permission("read")
	if calendar.docstatus != 1:
		frappe.throw(_("Only a submitted CSS Production Calendar can be used for planning."))

	return [
		{
			"period": row.period,
			"period_start": row.period_start,
			"period_end": row.period_end,
			"calendar_days": row.calendar_days,
			"holiday_days": row.holiday_days,
			"working_days": row.working_days,
		}
		for row in calendar.monthly_breakdown
	]
