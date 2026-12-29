# CSS-RMS attendance integration token (design for review)

Status: **draft for the RMS owner or developer. Nothing here has been applied to CSS-RMS or run against it.**
The Production app side is built and tested (Attendance Settings, Test connection, Pull attendance now, hourly pull).
This page describes the small feature RMS needs so the two can talk safely.

## In plain words

An RMS administrator creates a special key on a new "Integrations" screen. The key can do one thing: read attendance
(who clocked in, which day, how many hours). It has an expiry date, can be limited to the Production server's address,
and can be switched off or deleted at any moment. It cannot log in, see money, requisitions, people's personal details
or change anything. When the work is finished, delete the key and the door is closed.

## Change boundary (RMS Production Change Protocol, step 2)

| Field | Detail |
|---|---|
| CHANGE | Add one table (`IntegrationToken`), one admin screen to create and revoke tokens, one read-only endpoint `GET /api/integration/attendance` |
| MUST REMAIN UNCHANGED | Login, JWT handling, every existing route and screen, `HRAttendanceRecord` (read only), billing gate behaviour for normal users |
| AFFECTED FILES | `schema.prisma` (+ one migration), `serve.js` (one route, mounted before the JWT and billing gates), one admin component |
| POTENTIALLY AFFECTED | Rate limiters, audit log, the `/api` middleware chain order |
| OUT OF SCOPE | Writing to RMS from outside, any other endpoint accepting this token, sharing personal data |

## The key

* Created by a Super Admin only. Shown **once** at creation; only a SHA-256 hash is stored (same idea as the existing token revocation list).
* Format: a long random string, for example `rmsint_` + 48 random bytes in base64url.
* Fields: `id, name, tokenHash, scope, expiresAt, revokedAt, allowedIps, lastUsedAt, createdBy, createdAt`.
* `scope` is fixed to `attendance:read`. Default expiry 30 days, maximum 90.
* `allowedIps`: optional list. Recommended: the Production server's IP once it exists.
* Actions on the screen: Create, Switch off (sets `revokedAt`), Delete. A switched-off or deleted key stops working immediately.

## The endpoint

`GET /api/integration/attendance?from=YYYY-MM-DD&to=YYYY-MM-DD` with header `Authorization: Bearer <key>`.

Checks, in this order, all must pass or the answer is `401` (never reveal which check failed):
1. Key hash found, not revoked, not expired.
2. `scope` is `attendance:read`.
3. Caller IP is on `allowedIps` when that list is not empty.
4. Window is valid and at most 31 days; `to` not in the future.
5. Rate limit: for example 60 requests per hour per key.

Answer: `{ "rows": [ { "staffId", "date", "hoursWorked", "manualStatus" } ], "generatedAt": "..." }`.
Only those four columns of `HRAttendanceRecord`. No names, phone numbers, salaries or punch times.
Every use writes one audit line: key id, caller IP, window, row count. `lastUsedAt` is updated.

## Sketch (for the developer to adapt, not to paste)

```js
// schema.prisma
model IntegrationToken {
  id         Int       @id @default(autoincrement())
  name       String
  tokenHash  String    @unique
  scope      String    @default("attendance:read")
  expiresAt  DateTime
  revokedAt  DateTime?
  allowedIps String?   // comma separated, optional
  lastUsedAt DateTime?
  createdBy  String
  createdAt  DateTime  @default(now())
}

// serve.js: mount BEFORE app.use('/api', hrBillingGate) and the JWT gate
app.get('/api/integration/attendance', integrationLimiter, async (req, res) => {
  const deny = () => res.status(401).json({ error: 'Unauthorized' });
  const raw = (req.headers.authorization || '').replace(/^Bearer /, '');
  if (!raw) return deny();
  const hash = crypto.createHash('sha256').update(raw).digest('hex');
  const tok = await prisma.integrationToken.findUnique({ where: { tokenHash: hash } });
  if (!tok || tok.revokedAt || tok.expiresAt < new Date() || tok.scope !== 'attendance:read') return deny();
  const ips = (tok.allowedIps || '').split(',').map(s => s.trim()).filter(Boolean);
  if (ips.length && !ips.includes(req.ip)) return deny();
  const { from, to } = req.query;
  // validate: YYYY-MM-DD, from <= to <= today, at most 31 days
  const rows = await prisma.hRAttendanceRecord.findMany({
    where: { date: { gte: new Date(from), lte: new Date(to) } },
    select: { staffId: true, date: true, hoursWorked: true, manualStatus: true },
  });
  await prisma.integrationToken.update({ where: { id: tok.id }, data: { lastUsedAt: new Date() } });
  // write one audit line here (key id, ip, window, rows.length)
  res.json({ rows, generatedAt: new Date().toISOString() });
});
```

Use a constant-time lookup (the hash comparison above is by unique index, so no timing leak on the secret).
Make sure `req.ip` is correct behind your reverse proxy (`trust proxy`).

## Rollout (follow the RMS protocol: validate, diff, build, test, then deploy)

1. Developer implements and tests on a **local copy** of the RMS database. RMS has no staging, so never test against live.
2. Review the diff against the change boundary above. Deploy in a quiet period.
3. A Super Admin creates a key: name "Production attendance", 30 days, limited to the Production server's IP.
4. Paste the key into the Production app: **Attendance Settings, CSS-RMS link** (address `https://cssgrouprms.com`).
   Do not paste it anywhere else, and never into a chat.
5. Press **Test connection** in Production. It should say the token works. Then **Pull attendance now** to load the last days.
6. Leave the link on: Production reads again every hour. When the work is done, **switch off the key in RMS**, and untick the link in Production.

## What the Production side already guarantees

* Only the site's own address and the one fixed path above are ever called; redirects are not followed; https only; private-network addresses refused.
* The key is stored encrypted and never displayed again. The test reports status and a row count, never the content.
* Hand-marked absence, leave and holiday rows and rows with no hours are skipped, never guessed. Repeating a pull creates no duplicates.
* If RMS is down or the key is switched off, the hourly job records the problem on the settings page and stops harmlessly.

## Review of the RMS change (commit a43c535), 2026-12-29

Read-only review of the diff. Not run against live RMS.

* Matches the design: hashed key shown once; 30 days default, 90 maximum; optional allowed addresses; one endpoint returning four columns over a window of at most 31 days; every refusal is the same plain 401; per-key and bad-attempt rate limits; one log line per use; Super Admin only for create, switch off and delete.
* Queries are parameterised. The route is mounted before the billing gate and does not use the sign-in system. The Integrations screen does not render the key as HTML.
* Window rule to know: RMS refuses a window that ends after today **in UTC**. The Production side now builds its window from the UTC date, so the hour after local midnight is not refused.
* Left for the RMS owner: confirm nginx passes the caller's real address (needed only if allowed addresses are set), and create and use a key on the live screen. Neither was checked here.
