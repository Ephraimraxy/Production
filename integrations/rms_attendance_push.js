#!/usr/bin/env node
/**
 * Pushes daily attendance from CSS-RMS to the Production app.
 *
 * READ-ONLY on the RMS side: it runs one SELECT on "HRAttendanceRecord" and never writes to RMS.
 * Nothing in the CSS-RMS code base is changed. Run it from cron on the RMS host, e.g. every 30 minutes.
 *
 * Environment:
 *   RMS_DATABASE_URL     read-only Postgres URL for the RMS database (a SELECT-only database user)
 *   PRODUCTION_URL       e.g. https://production.example.com
 *   PRODUCTION_API_KEY / PRODUCTION_API_SECRET   from the "CSS Attendance Feed" user in the Production app
 *   DAYS_BACK            how many days to re-send (default 3, max 31)
 *
 * Usage:  node rms_attendance_push.js [--dry-run] [--from-json rows.json]
 */
"use strict";

const BATCH = 500;

/** Turn RMS attendance rows into the Production app's rows. Returns { rows, skipped }. */
function mapRows(records) {
  const rows = [];
  const skipped = { noHours: 0, manualOverride: 0, invalid: 0 };
  for (const r of records || []) {
    const staffId = String(r.staffId ?? "").trim();
    const date = r.date instanceof Date ? r.date.toISOString().slice(0, 10) : String(r.date ?? "").slice(0, 10);
    if (!staffId || !/^\d{4}-\d{2}-\d{2}$/.test(date)) { skipped.invalid++; continue; }
    // A person marked by hand as absent/leave/holiday is not a clock reading; leave it to the supervisor.
    if (r.manualStatus && r.manualStatus !== "P") { skipped.manualOverride++; continue; }
    const hours = r.hoursWorked;
    if (hours === null || hours === undefined || Number.isNaN(Number(hours))) { skipped.noHours++; continue; }
    const minutes = Math.round(Number(hours) * 60);
    if (minutes < 0 || minutes > 1440) { skipped.invalid++; continue; }
    rows.push({ employee: staffId, date, minutes_present: minutes });
  }
  return { rows, skipped };
}

async function post(baseUrl, key, secret, rows, fetchImpl = fetch) {
  const totals = { saved: 0, updated: 0, errors: [] };
  for (let i = 0; i < rows.length; i += BATCH) {
    const res = await fetchImpl(`${baseUrl.replace(/\/$/, "")}/api/method/css_group_core.attendance_store.import_rms_attendance`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `token ${key}:${secret}` },
      body: JSON.stringify({ rows: rows.slice(i, i + BATCH) }),
    });
    if (!res.ok) throw new Error(`Production app answered HTTP ${res.status}`);
    const m = (await res.json()).message;
    totals.saved += m.saved; totals.updated += m.updated; totals.errors.push(...m.errors);
  }
  return totals;
}

async function readFromRms(url, daysBack) {
  const { Client } = require("pg");
  const client = new Client({ connectionString: url });
  await client.connect();
  try {
    const { rows } = await client.query(
      `SELECT "staffId", "date", "hoursWorked", "manualStatus" FROM "HRAttendanceRecord"
       WHERE "date" >= CURRENT_DATE - $1::int ORDER BY "date"`, [daysBack]);
    return rows;
  } finally { await client.end(); }
}

async function main(argv, env) {
  const dry = argv.includes("--dry-run");
  const jsonIdx = argv.indexOf("--from-json");
  const daysBack = Math.min(Math.max(parseInt(env.DAYS_BACK || "3", 10) || 3, 1), 31);
  const records = jsonIdx >= 0
    ? JSON.parse(require("fs").readFileSync(argv[jsonIdx + 1], "utf8"))
    : await readFromRms(env.RMS_DATABASE_URL, daysBack);
  const { rows, skipped } = mapRows(records);
  console.log(`Read ${records.length} RMS rows; sending ${rows.length}; skipped`, skipped);
  if (dry) return console.log("Dry run: nothing sent.");
  for (const k of ["PRODUCTION_URL", "PRODUCTION_API_KEY", "PRODUCTION_API_SECRET"]) {
    if (!env[k]) throw new Error(`Set ${k}.`);
  }
  const out = await post(env.PRODUCTION_URL, env.PRODUCTION_API_KEY, env.PRODUCTION_API_SECRET, rows);
  console.log(`Production app: ${out.saved} new, ${out.updated} updated, ${out.errors.length} rejected.`);
  if (out.errors.length) process.exitCode = 2;
}

module.exports = { mapRows, post };
if (require.main === module) main(process.argv.slice(2), process.env).catch((e) => { console.error(e.message); process.exit(1); });
