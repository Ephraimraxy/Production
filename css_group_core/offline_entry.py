"""Receive entries typed on a phone while offline.

Entries land in a review inbox (CSS Offline Entry). They never change a
production run directly: a supervisor checks and applies them. The device
time is kept next to the receipt time so late entries are visible.
"""
import json
import re

import frappe
from frappe.utils import get_datetime, now_datetime

ENTRY_TYPES = ("Downtime", "Output", "Attendance", "Note")
MAX_BATCH = 200
MAX_PAYLOAD_CHARS = 20000
MAX_PAYLOAD_DEPTH = 5
# What the phone page makes (a UUID, or a timestamp-and-random fallback). Nothing that could carry markup.
CLIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,100}$")


def payload_depth(value, limit=MAX_PAYLOAD_DEPTH + 2):
	"""How deeply lists and objects are nested, counted without recursion and stopping past ``limit``."""
	deepest = 0
	stack = [(value, 0)]
	while stack:
		item, depth = stack.pop()
		if isinstance(item, dict):
			children = item.values()
		elif isinstance(item, list):
			children = item
		else:
			continue
		depth += 1
		deepest = max(deepest, depth)
		if deepest > limit:
			return deepest
		stack.extend((child, depth) for child in children)
	return deepest


def validate_entry(entry):
	"""Return a cleaned dict or raise ValueError with a plain message."""
	if not isinstance(entry, dict):
		raise ValueError("Entry must be an object.")
	raw_id = entry.get("client_id")
	client_id = raw_id.strip() if isinstance(raw_id, str) else ""
	if not CLIENT_ID_PATTERN.match(client_id):
		raise ValueError("Entry has no valid device ID.")
	if entry.get("entry_type") not in ENTRY_TYPES:
		raise ValueError("Entry type must be one of: " + ", ".join(ENTRY_TYPES) + ".")
	try:
		raw_time = str(entry.get("entered_at") or "")
		if raw_time.endswith("Z"):
			# Phones send UTC so a phone's own clock zone cannot skew the lateness figure.
			from frappe.utils import convert_utc_to_system_timezone

			entered_at = convert_utc_to_system_timezone(get_datetime(raw_time[:-1].replace("T", " ").split(".")[0])).replace(tzinfo=None)
		else:
			entered_at = get_datetime(raw_time)
	except Exception:
		entered_at = None
	if not entered_at:
		raise ValueError("Entry time is missing or not a valid date and time.")
	payload = entry.get("payload")
	if not isinstance(payload, dict) or not payload:
		raise ValueError("Entry details are empty.")
	if payload_depth(payload) > MAX_PAYLOAD_DEPTH:
		raise ValueError("Entry details are too deeply nested.")
	try:
		size = len(json.dumps(payload))
	except (TypeError, ValueError, RecursionError):
		raise ValueError("Entry details could not be read.") from None
	if size > MAX_PAYLOAD_CHARS:
		raise ValueError("Entry details are too long.")
	return {"client_id": client_id, "entry_type": entry["entry_type"],
		"entered_at": entered_at, "payload": payload}


def minutes_late(entered_at, received_at):
	return max(0, int((received_at - entered_at).total_seconds() // 60))


@frappe.whitelist()
def submit_offline_entries(entries):
	"""Accept a batch. Safe to retry: an entry already received is reported
	as 'duplicate' and not stored twice. One bad entry does not stop others."""
	frappe.only_for(("CSS Core User", "CSS Core Manager", "System Manager"))
	if isinstance(entries, str):
		try:
			entries = json.loads(entries)
		except (ValueError, RecursionError):
			frappe.throw("The entries could not be read. Send a list of entries.")
	if not isinstance(entries, list) or len(entries) > MAX_BATCH:
		frappe.throw(f"Send a list of at most {MAX_BATCH} entries.")
	results = []
	for raw in entries:
		cid = raw.get("client_id") if isinstance(raw, dict) else None
		try:
			clean = validate_entry(raw)
		except ValueError as exc:
			results.append({"client_id": cid, "status": "error", "message": str(exc)})
			continue
		if frappe.db.exists("CSS Offline Entry", {"client_id": clean["client_id"]}):
			results.append({"client_id": cid, "status": "duplicate"})
			continue
		received = now_datetime()
		doc = frappe.get_doc({
			"doctype": "CSS Offline Entry", "client_id": clean["client_id"],
			"entry_type": clean["entry_type"], "entered_at": clean["entered_at"],
			"received_at": received, "late_minutes": minutes_late(clean["entered_at"], received),
			"payload": json.dumps(clean["payload"]),
		})
		try:
			# Created here only (see has_offline_entry_permission): a phone user cannot create entries directly.
			doc.insert(ignore_permissions=True)
		except (frappe.UniqueValidationError, frappe.DuplicateEntryError):
			# The same entry arrived on another request between our check and our insert.
			results.append({"client_id": cid, "status": "duplicate"})
			continue
		results.append({"client_id": cid, "status": "saved"})
	return results


@frappe.whitelist()
def get_entry_choices():
	"""Drop-down lists for the phone page, cached on the device."""
	frappe.only_for(("CSS Core User", "CSS Core Manager", "System Manager"))
	reasons = frappe.get_all("CSS Downtime Reason", filters={"is_enabled": 1},
		fields=["name", "category"], order_by="category, name")
	return {"entry_types": list(ENTRY_TYPES), "downtime_reasons": reasons}


@frappe.whitelist()
def get_session_info():
	"""Lets the static phone page confirm sign-in and obtain its request token."""
	frappe.only_for(("CSS Core User", "CSS Core Manager", "System Manager"))
	return {"user": frappe.session.user, "csrf_token": frappe.sessions.get_csrf_token()}
