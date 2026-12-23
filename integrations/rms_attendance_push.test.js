"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { mapRows, post } = require("./rms_attendance_push");

test("maps hours to minutes and skips unusable rows", () => {
  const { rows, skipped } = mapRows([
    { staffId: " 101 ", date: new Date("2026-12-01T00:00:00Z"), hoursWorked: 8.5, manualStatus: null },
    { staffId: "102", date: "2026-12-01", hoursWorked: 7.333, manualStatus: "P" },
    { staffId: "103", date: "2026-12-01", hoursWorked: null },
    { staffId: "104", date: "2026-12-01", hoursWorked: 0, manualStatus: "L" },
    { staffId: "", date: "2026-12-01", hoursWorked: 8 },
    { staffId: "105", date: "bad", hoursWorked: 8 },
    { staffId: "106", date: "2026-12-01", hoursWorked: 30 },
  ]);
  assert.deepStrictEqual(rows, [
    { employee: "101", date: "2026-12-01", minutes_present: 510 },
    { employee: "102", date: "2026-12-01", minutes_present: 440 },
  ]);
  assert.deepStrictEqual(skipped, { noHours: 1, manualOverride: 1, invalid: 3 });
});

test("sends in batches with the token and stops on an HTTP error", async () => {
  const calls = [];
  const ok = async (url, opts) => { calls.push([url, opts]); return { ok: true, json: async () => ({ message: { saved: 1, updated: 0, errors: [] } }) }; };
  const rows = Array.from({ length: 501 }, (_, i) => ({ employee: String(i), date: "2026-12-01", minutes_present: 1 }));
  const out = await post("https://p.example/", "k", "s", rows, ok);
  assert.strictEqual(calls.length, 2);
  assert.strictEqual(out.saved, 2);
  assert.strictEqual(calls[0][1].headers.Authorization, "token k:s");
  assert.ok(calls[0][0].startsWith("https://p.example/api/method/"));
  await assert.rejects(post("https://p.example", "k", "s", rows, async () => ({ ok: false, status: 403 })), /HTTP 403/);
});
