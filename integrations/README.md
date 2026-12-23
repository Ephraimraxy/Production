# Integrations

`rms_attendance_push.js` sends daily attendance from CSS-RMS (table `HRAttendanceRecord`) to this app.

- Read-only on RMS: one SELECT, run with a SELECT-only database user. No RMS code is changed.
- Hand-marked absence/leave/holiday rows and rows without hours are skipped and counted, not guessed.
- In the Production app create a user with ONLY the role `CSS Attendance Feed`, generate its API key and secret,
  and put them in the script's environment. That role can create attendance records and nothing else.
- Safe to re-run: the same person and day is updated, not duplicated. Re-sends the last `DAYS_BACK` days (default 3).
- Test without touching RMS: `node rms_attendance_push.js --dry-run --from-json rows.json`.
- Unit tests: `node --test` in this folder.
- Staff numbers must match the employee numbers used in the Production app (the RMS `staffId`).
