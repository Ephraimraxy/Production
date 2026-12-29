"""The CSS-RMS link settings and a safe, read-only connection test.

The address and token live in CSS Attendance Settings so an administrator can place or change them at any time.
The test sends one GET request and reports only the status, never the content it receives. Only https is allowed, and
addresses that point inside a private network are refused, so the test cannot be used to probe internal services.
"""

import ipaddress
import socket
from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.utils import now_datetime

from css_group_core.organizational_unit_admin import ADMIN_ROLES


def check_address(url):
	"""Return the host name if the address is acceptable, else raise a plain-language error."""
	parsed = urlparse((url or "").strip())
	if parsed.scheme != "https" or not parsed.hostname:
		frappe.throw(_("The CSS-RMS address must start with https:// and name a host."))
	if parsed.username or parsed.password:
		frappe.throw(_("Do not put a user name or password in the address. Use the token field."))
	try:
		infos = socket.getaddrinfo(parsed.hostname, parsed.port or 443, proto=socket.IPPROTO_TCP)
	except socket.gaierror:
		frappe.throw(_("That address could not be found. Check the spelling."))
	for info in infos:
		ip = ipaddress.ip_address(info[4][0])
		if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
			frappe.throw(_("That address points inside a private network, so it cannot be tested from here."))
	return parsed.hostname


ENDPOINT_PATH = "/api/integration/attendance"
MAX_BYTES = 5_000_000
MAX_ROWS = 20000
CHUNK = 1500


def utc_today():
	"""RMS refuses a window that ends after today in UTC, so the window is always built from the UTC date,
	whatever time zone this site uses (otherwise the hour after local midnight would be refused)."""
	from datetime import datetime, timezone

	return datetime.now(timezone.utc).date()


def endpoint_for(base_url):
	"""Only the site's own origin is used, plus the one fixed read-only path. Nothing else on RMS is ever called."""
	parsed = urlparse((base_url or "").strip())
	return f"{parsed.scheme}://{parsed.netloc}{ENDPOINT_PATH}"


def _require_manager():
	if frappe.session.user != "Administrator" and not set(frappe.get_roles()).intersection(ADMIN_ROLES):
		frappe.throw(_("Only CSS Core Managers and System Managers can use the CSS-RMS link."), frappe.PermissionError)


def _settings_ready():
	settings = frappe.get_doc("CSS Attendance Settings")
	if not settings.rms_link_enabled or not settings.rms_url:
		frappe.throw(_("Tick Use the CSS-RMS link and enter the address first."))
	token = settings.get_password("rms_token", raise_exception=False)
	if not token:
		frappe.throw(_("Paste the access token first."))
	check_address(settings.rms_url)
	return settings, token


def fetch_rows(settings, token, date_from, date_to):
	"""One read-only GET. Returns (status_code, records). Redirects are not followed and the answer is size-limited."""
	import requests

	response = requests.get(
		endpoint_for(settings.rms_url),
		params={"from": str(date_from), "to": str(date_to)},
		headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
		timeout=20,
		allow_redirects=False,
	)
	if response.status_code != 200:
		return response.status_code, []
	if len(response.content) > MAX_BYTES:
		frappe.throw(_("RMS sent more than expected. Use a shorter window."))
	try:
		data = response.json()
	except ValueError:
		frappe.throw(_("RMS did not answer in the expected format."))
	records = data.get("rows") if isinstance(data, dict) else None
	if not isinstance(records, list) or len(records) > MAX_ROWS:
		frappe.throw(_("RMS did not answer in the expected format."))
	return 200, records


def map_rows(records):
	"""RMS rows to this app's rows. Same rules as the feed script: hand-marked days and rows without hours are skipped, not guessed."""
	rows, skipped = [], {"no_hours": 0, "manual_override": 0, "invalid": 0}
	for r in records:
		if not isinstance(r, dict):
			skipped["invalid"] += 1
			continue
		staff = str(r.get("staffId") if r.get("staffId") is not None else "").strip()
		day = str(r.get("date") or "")[:10]
		if not staff or len(day) != 10 or day[4] != "-" or day[7] != "-":
			skipped["invalid"] += 1
			continue
		manual = r.get("manualStatus")
		if manual and manual != "P":
			skipped["manual_override"] += 1
			continue
		hours = r.get("hoursWorked")
		if hours is None or isinstance(hours, bool):
			skipped["no_hours"] += 1
			continue
		try:
			minutes = round(float(hours) * 60)
		except (TypeError, ValueError):
			skipped["no_hours"] += 1
			continue
		if minutes < 0 or minutes > 1440:
			skipped["invalid"] += 1
			continue
		rows.append({"employee": staff, "date": day, "minutes_present": minutes})
	return rows, skipped


@frappe.whitelist()
def test_connection():
	_require_manager()
	import requests

	settings, token = _settings_ready()
	today = utc_today()
	try:
		status, records = fetch_rows(settings, token, today, today)
		if status == 200:
			outcome = _("Reached RMS (status 200). The token works and returned {0} rows for today.").format(len(records))
		else:
			outcome = _("Reached the address. It answered with status {0}.").format(status)
			if status in (401, 403):
				outcome += " " + _("The token was not accepted: it may be wrong, expired, switched off, or this server's address is not on its allowed list.")
			elif 300 <= status < 400:
				outcome += " " + _("It redirected somewhere else; enter the final address.")
			elif status == 404:
				outcome += " " + _("The attendance integration is not installed on RMS yet.")
		ok = status == 200
	except requests.RequestException as error:
		outcome = _("Could not connect: {0}").format(type(error).__name__)
		ok = False
	message = f"{now_datetime().strftime('%Y-%m-%d %H:%M')} - {outcome}"
	frappe.db.set_single_value("CSS Attendance Settings", "rms_last_test", message)
	return {"ok": ok, "message": message}


@frappe.whitelist()
def pull_attendance(days_back=None):
	"""Read the last few days of attendance from RMS and store them. Read-only on RMS; safe to repeat."""
	_require_manager()
	return _pull(days_back)


def _pull(days_back=None):
	from frappe.utils import add_days

	from css_group_core.attendance_store import import_rms_attendance

	settings, token = _settings_ready()
	days = min(max(int(days_back or settings.rms_days_back or 3), 1), 31)
	today = utc_today()
	status, records = fetch_rows(settings, token, add_days(today, -(days - 1)), today)
	if status != 200:
		message = _("RMS answered with status {0}; nothing was stored.").format(status)
		frappe.db.set_single_value("CSS Attendance Settings", "rms_last_pull", f"{now_datetime():%Y-%m-%d %H:%M} - {message}")
		return {"ok": False, "message": message}
	rows, skipped = map_rows(records)
	saved = updated = errors = 0
	for i in range(0, len(rows), CHUNK):
		out = import_rms_attendance(rows[i:i + CHUNK])
		saved, updated, errors = saved + out["saved"], updated + out["updated"], errors + len(out["errors"])
	message = _("Read {0} rows from RMS: {1} new, {2} updated, {3} skipped (hand-marked {4}, no hours {5}, invalid {6}), {7} rejected.").format(
		len(records), saved, updated, sum(skipped.values()), skipped["manual_override"], skipped["no_hours"], skipped["invalid"], errors)
	frappe.db.set_single_value("CSS Attendance Settings", "rms_last_pull", f"{now_datetime():%Y-%m-%d %H:%M} - {message}")
	return {"ok": True, "message": message, "saved": saved, "updated": updated, "skipped": skipped}


def pull_attendance_scheduled():
	"""Hourly. Does nothing unless an administrator switched the link on and the attendance source uses RMS."""
	from css_group_core.attendance_source import APP

	try:
		settings = frappe.get_doc("CSS Attendance Settings")
		if not settings.rms_link_enabled or not settings.rms_url or settings.attendance_source == APP:
			return
		_pull()
	except Exception as error:
		frappe.log_error(title="CSS-RMS attendance pull failed", message=type(error).__name__)
		frappe.db.set_single_value("CSS Attendance Settings", "rms_last_pull",
			f"{now_datetime():%Y-%m-%d %H:%M} - Could not read from RMS ({type(error).__name__}). Try Test connection.")


def validate_settings(doc, method=None):
	"""Refuse a malformed address when the link is switched on."""
	if doc.get("rms_link_enabled"):
		url = (doc.get("rms_url") or "").strip()
		parsed = urlparse(url)
		if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
			frappe.throw(_("The CSS-RMS address must start with https:// and must not contain a user name or password."))
		if int(doc.get("rms_days_back") or 0) < 1:
			frappe.throw(_("Re-read at least the last 1 day."))
