"""Choose which attendance record production reports use.

Two feeds exist: the CSS-RMS fingerprint (ZKTeco) data and the production
app's own records. An admin picks one or both in CSS Attendance Settings.
Each feed is a list of {"employee", "date", "minutes_present"} dicts.
Nothing here writes to either source.
"""

RMS = "CSS-RMS Fingerprint"
APP = "Production App Records"
BOTH = "Both (Compare)"
SOURCES = (RMS, APP, BOTH)


def _index(rows):
	out = {}
	for row in rows or []:
		key = (row["employee"], str(row["date"]))
		minutes = row.get("minutes_present")
		if minutes is None or minutes < 0:
			raise ValueError(f"Invalid minutes for {key[0]} on {key[1]}.")
		out[key] = minutes
	return out


def resolve_attendance(source, rms_rows, app_rows, tolerance_minutes=15):
	"""Return {"rows": [...], "flags": [...]} for the chosen source.

	With "Both (Compare)" the production app record is used where present,
	otherwise the fingerprint record; people missing from one feed or whose
	times differ by more than the tolerance are flagged, never overwritten.
	"""
	if source not in SOURCES:
		raise ValueError("Unknown attendance source.")
	rms, app = _index(rms_rows), _index(app_rows)
	if source == RMS:
		chosen, flags = rms, []
	elif source == APP:
		chosen, flags = app, []
	else:
		chosen, flags = {}, []
		for key in sorted(set(rms) | set(app)):
			if key in rms and key in app:
				chosen[key] = app[key]
				if abs(rms[key] - app[key]) > tolerance_minutes:
					flags.append({"employee": key[0], "date": key[1], "issue": "Times differ",
						"rms_minutes": rms[key], "app_minutes": app[key]})
			elif key in rms:
				chosen[key] = rms[key]
				flags.append({"employee": key[0], "date": key[1], "issue": "Missing in production app records"})
			else:
				chosen[key] = app[key]
				flags.append({"employee": key[0], "date": key[1], "issue": "Missing in CSS-RMS fingerprint"})
	rows = [{"employee": k[0], "date": k[1], "minutes_present": v} for k, v in sorted(chosen.items())]
	return {"rows": rows, "flags": flags}


def get_selected_source():
	import frappe

	return frappe.db.get_single_value("CSS Attendance Settings", "attendance_source") or BOTH
