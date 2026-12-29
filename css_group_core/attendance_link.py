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


@frappe.whitelist()
def test_connection():
	if frappe.session.user != "Administrator" and not set(frappe.get_roles()).intersection(ADMIN_ROLES):
		frappe.throw(_("Only CSS Core Managers and System Managers can test the link."), frappe.PermissionError)
	import requests

	settings = frappe.get_doc("CSS Attendance Settings")
	if not settings.rms_link_enabled or not settings.rms_url:
		frappe.throw(_("Tick Use the CSS-RMS link and enter the address first."))
	check_address(settings.rms_url)
	headers = {}
	token = settings.get_password("rms_token", raise_exception=False)
	if token:
		headers["Authorization"] = f"Bearer {token}"
	try:
		response = requests.get(settings.rms_url.strip(), headers=headers, timeout=10, allow_redirects=False)
		outcome = _("Reached the address. It answered with status {0}.").format(response.status_code)
		if response.status_code in (401, 403):
			outcome += " " + _("The token was not accepted.")
		elif 300 <= response.status_code < 400:
			outcome += " " + _("It redirected somewhere else; enter the final address.")
		ok = response.status_code < 400
	except requests.RequestException as error:
		outcome = _("Could not connect: {0}").format(type(error).__name__)
		ok = False
	message = f"{now_datetime().strftime('%Y-%m-%d %H:%M')} - {outcome}"
	frappe.db.set_single_value("CSS Attendance Settings", "rms_last_test", message)
	return {"ok": ok, "message": message}


def validate_settings(doc, method=None):
	"""Refuse a malformed address when the link is switched on."""
	if doc.get("rms_link_enabled"):
		url = (doc.get("rms_url") or "").strip()
		parsed = urlparse(url)
		if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
			frappe.throw(_("The CSS-RMS address must start with https:// and must not contain a user name or password."))
		if int(doc.get("rms_days_back") or 0) < 1:
			frappe.throw(_("Re-read at least the last 1 day."))
