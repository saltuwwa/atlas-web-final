# Calendar page, Google sign-in and "Add to Google Calendar" — tech spec

Date: 2026-12-16 · Branch: `feature/google-calendar` · Status: interview done, awaiting approval

Decisions in this spec were made by the product owner in an interview unless marked **(call)**. Items marked
**(call)** were decided while writing the spec and are listed together in section 12. Correct any of them before the
build starts.

## 1. Intent

A student who saved scholarships in Atlas should see every date that matters in one calendar inside the site, know
which ones to act on first, and be able to push them into their own Google Calendar with one click so the dates follow
them outside Atlas. Signing in with Google removes the need to invent a username and password.

**The person.** Aigerim, 20, third year at a university in Almaty. She has saved four scholarships in Atlas, runs her
life from Google Calendar on her phone, and opens Atlas only now and then.

**The moment (confirmed by the product owner).** Two things go wrong for her today: she forgets a deadline because it
lives only inside Atlas, and she starts preparing too late, for example asking for a recommendation letter three days
before it is due. Atlas already calculates a "start preparing" date per required document, but shows it only on the
Today tab.

**The core action.** Aigerim clicks "Add all to Google Calendar" once, and every deadline and start-preparing date
for her saved scholarships appears in her Google Calendar with reminders. That button is the main control on the page
and the thing the demo shows. Adding a single event is secondary.

## 2. What the product owner asked for

- A calendar inside the site.
- Next to it, a list of events sorted by priority.
- The calendar shows the deadlines and the main events.
- A button "Add to Google Calendar".
- Google sign-in (Google OAuth) and access to the user's Google Calendar.
- The app runs locally on port 8000 and on Vercel at `https://atlas-planner-flame.vercel.app`.

## 3. Goals, non-goals, anti-goals

**Goals**

1. A student can sign in with a Google account and land in the workspace, with no password.
2. A new "Calendar" tab shows a month grid and a priority-sorted list of the student's events.
3. Any event, or all of them, can be added to the student's Google Calendar; adding twice never creates duplicates.
4. Everything that exists today keeps working when Google is not configured (local preview, Docker, tests).

**Non-goals (confirmed)**

- Reading the student's existing Google Calendar events or showing them in Atlas.
- Background or scheduled syncing. Vercel has no worker; Atlas talks to Google only while the student has it open.
- Adding new events to Google without a click. Atlas maintains what she added; it never adds on its own.
- Merging an existing password account with a Google account, or signing in to one account both ways.
- A calendar for coordinators. They have no saved scholarships.
- Week/day views, drag-and-drop, creating custom events.
- Apple/Outlook calendars or `.ics` export.
- Choosing which Google calendar to write to. It is always her primary one.
- Publishing or verifying the Google app. It stays in Testing mode (section 8).
- Deploying to Vercel as part of this work (section 10).

**Anti-goals**

- Google refresh tokens readable in the database, API responses, logs or the browser.
- Duplicate events in the student's Google Calendar.
- Asking for calendar permission at sign-in, before the student has asked for anything calendar-related.
- A hard dependency on Google: missing Google credentials must not break startup or tests.
- An event in her Google Calendar that Atlas no longer stands behind: a wrong date, or a dropped scholarship.

## 4. How the relevant parts work today

- `main.py` mounts two routers under `/api` (`routers.py`, `scout/api.py`) and serves `static/` at `/`.
- Accounts: `users(id, username unique, digest not null, role)`. `POST /api/register` and `/api/login` return
  `{"token": <HS256 JWT, 4 h, sub=user id>}` (`services.py: token, current`).
- The browser keeps the token in `sessionStorage.token` and sends it as `Authorization: Bearer` (`static/app.js`).
- Student tabs are `Today, Discover, My plan, Atlas, Profile` (`static/app.js` ~line 491). Personal tabs render through
  `workspace()` in `static/scout.js`.
- Saved scholarships are `applications` rows joined to `opportunities` (which hold `deadline`).
  `scout.context.build(db, uid, "plan")["saved"]` returns them.
- `scout.engine.roadmap(db, uid)` turns each required document of a saved, verified scholarship into a preparation
  task with a `start` date, a `done` flag and `priority`. `start` can be a date the student chose
  (`PATCH /api/roadmap/{aid}/{iid}`); `priority` is `"urgent"` when the *default* start (deadline minus preparation
  days) is 3 days away or less, and ignores the student's own date.
- `POST /api/login` calls `hasher.verify(user.digest, …)` with no guard for a missing digest.
- The student profile (`scout.domain.Student`) has `reminders` (days before a deadline, from 30/14/7/3/1) and
  `timezone`.
- `httpx` is already a dependency, and scraper tests fake HTTP with `httpx.MockTransport`.
- Schema changes go through Alembic (`migrations/versions`, head is `scout01`). `preview.py` builds SQLite with
  `Base.metadata.create_all` plus hand-written `ALTER TABLE` for older preview databases.
- Project rules in `CLAUDE.md` apply: committed migrations are frozen (add a new revision, following
  `.claude/skills/new-migration/SKILL.md`, and try it on `folio_test` before anything migrates `folio`); root
  files use the compact code style and `scout/` the black style; `.env` is never edited or printed; another student's
  resource answers 404; every feature keeps working offline; `README.md` is English and `docs/ATLAS_RU.md` Russian,
  and both are graded with the code; `docs/test-results.txt` is rewritten only by `/verify`.
- A gitignored `credentials.json` (Google's downloaded web-client file) is in the project root with the three redirect
  URIs below already registered.

## 5. Approaches

**A. Server-side OAuth, Calendar API writes from the backend (chosen).** The backend runs the authorization-code flow,
stores an encrypted refresh token, and creates events through the Calendar REST API. One click adds any number of
events, Atlas knows what was added, can update an event when a deadline moves, and can remove it. Cost: a new table, a
stored secret, and Google's "sensitive scope" rules.

**B. No API, pre-filled Google Calendar links.** Each button opens `calendar.google.com/calendar/render?action=TEMPLATE…`
in a new tab. No permission, no stored token, no verification. But it is one tab and one confirmation per event, Atlas
never knows whether the event was saved, and nothing updates when a deadline changes. It also does not use the
calendar access that was asked for.

**C. Browser-only Google Identity Services.** The page gets a one-hour access token in JavaScript and calls the
Calendar API directly. Nothing secret is stored, but the student sees a Google popup again every hour, the logic moves
into the vanilla JS client, and sign-in still needs a server flow.

A is chosen because the request is explicitly for Google OAuth with calendar access, and it is the only one that gives
"add all" and keeps events correct when a scraped deadline changes. **(call — the product owner asked for OAuth and
calendar access but did not compare these options.)**

## 6. Design

### 6.1 Two separate Google consents

| Moment | Scopes requested | Result |
|---|---|---|
| "Continue with Google" on the sign-in dialog | `openid email profile` | Atlas account + normal Atlas token |
| First click on "Add to Google Calendar" | `openid email` + `https://www.googleapis.com/auth/calendar.events` | Encrypted refresh token stored for that Atlas user |

This keeps sign-in friction low, and lets students with a password account connect a calendar too. Both consents
return to the same redirect URI.

Redirect URIs registered in the Google client:

```
http://localhost:8000/api/auth/google/callback
http://127.0.0.1:8000/api/auth/google/callback
https://atlas-planner-flame.vercel.app/api/auth/google/callback
```

The backend builds the redirect URI from `PUBLIC_URL` when that variable is set, otherwise from the incoming request's
scheme and host. Vercel preview deployments will not work with Google (no wildcards); only the production domain.

### 6.2 Sign-in flow

1. `GET /api/auth/google/login` sets a short-lived nonce cookie (`HttpOnly`, `SameSite=Lax`, `Secure` on https) and
   redirects to Google. `state` is a JWT signed with `JWT_SECRET`: `{purpose:"login", nonce, exp: 10 min}`.
2. Google redirects to `GET /api/auth/google/callback?code&state`. The backend checks the state signature, expiry and
   that its nonce equals the cookie, then exchanges the code at `https://oauth2.googleapis.com/token`.
3. From the returned ID token it checks `iss`, `aud` (= our client ID), `exp` and `email_verified`. The token comes
   straight from Google over TLS, so signature verification is not required by OpenID Connect; the builder may add it.
4. The Google `sub` is the identity. If a user with that `google_sub` exists, use it. Otherwise create a student:
   `username` = the email's local part reduced to the existing username alphabet, with a number appended until it is
   unique; `digest` = the argon2 hash of a random secret that is thrown away; `email` and `google_sub` stored.
5. Redirect to `/#token=<Atlas JWT>`. The page moves the token into `sessionStorage`, removes the fragment with
   `history.replaceState`, and continues exactly as after a password login.

Failure (denied consent, bad state, unverified email, Google error) redirects to `/#google_error=<code>` and the page
shows a notice. The callback only ever redirects to fixed relative paths.

Such a user cannot use `POST /api/login`: no password matches the stored hash, so the endpoint answers its usual 401
with no code change. **(call)** `digest` stays `NOT NULL`, which avoids a nullable column, a guard in `login` and a
rebuild of the SQLite `users` table.

### 6.3 Calendar-connect flow

1. The signed-in page calls `POST /api/google/connect` (Bearer token). The response is `{url}`; the cookie nonce is
   set on this response. `state` = `{purpose:"calendar", uid, nonce, exp}`. The URL uses `access_type=offline`,
   `prompt=consent` (so Google always returns a refresh token), `include_granted_scopes=true`, and `login_hint` when
   the user's email is known.
2. The page remembers what the student was trying to add (in `sessionStorage`) and navigates to `url`.
3. The same callback sees `purpose:"calendar"`, verifies state as above, checks that `calendar.events` is in the
   granted scopes, encrypts the refresh token and stores it for `uid` together with the Google email.
4. Redirect to `/#calendar=connected`. The page opens the Calendar tab and finishes the pending add.

Connecting a calendar does not change how the student signs in. The connected Google account may differ from the one
used for sign-in; the Calendar tab shows which email is connected. **(call)** Connecting a different Google account
than the one stored starts with an empty record of added events (6.6).

### 6.4 Events and priority

`GET /api/calendar` builds the list on the fly; nothing new is stored for events themselves.

| Kind | One per | Date | Title |
|---|---|---|---|
| `deadline` | saved application | `opportunity.deadline` | `Deadline: <scholarship>` |
| `task` | unfinished roadmap task | the task's `start` date | `Start: <document> — <scholarship>` |

The "main events" are these preparation start dates (confirmed: both forgotten deadlines and late starts are the
problem). Deadlines come from every saved application, including coordinator-created scholarships that `roadmap()`
skips; tasks come from `roadmap()` unchanged.

Stable key per event: `d-<application id>` and `t-<application id>-<item id>`.

Priority is only about how soon the event is, with `days` = event date − today. For a task the event date is the
`start` the student sees, including their own override, not the roadmap's `priority` flag **(call)**:

| Priority | Deadline | Task |
|---|---|---|
| high | `days` ≤ 7 | `days` ≤ 3, including overdue |
| medium | 8–30 | 4–14 |
| low | later | later |

List order: high, medium, low; then date ascending; then title. The list contains upcoming deadlines and unfinished
tasks whose scholarship deadline has not passed. Past deadlines appear only in the month grid, muted.

Response shape:

```json
{
  "google": {"enabled": true, "connected": true, "email": "student@gmail.com"},
  "events": [
    {"key": "d-12", "kind": "deadline", "title": "Deadline: Honours Scholarship", "date": "2027-01-10",
     "days": 25, "priority": "medium", "application": 12, "opportunity": 40, "url": "https://…",
     "google": "none"}
  ]
}
```

`google` per event is `none`, `added`, or `stale` (added, but something Atlas sent to Google has changed since: 6.6).
The top-level `google` object also carries `"reconnect": true` when access was lost, and `"pending"`, the number of
events the next sync would update or remove (6.6).

### 6.5 Calendar tab

A new student tab "Calendar" between "My plan" and "Atlas".

```
Calendar                                   [ Add all to Google Calendar ]
Connected: student@gmail.com · Disconnect

 ‹  January 2027  ›   Today        |  By priority
 Mo Tu We Th Fr Sa Su              |  HIGH
              1  2  3              |  ● Deadline: Jackson Foundation     5 Jan · 4 days left
  4  5● 6  7  8  9 10●             |    [ Add to Google Calendar ]
 11 12 13 14○ 15 16 17             |  ○ Start: Transcript — Honours      today
 18 19 20 21 22 23 24              |    [ In Google Calendar ✓ ] Remove
 25 26 27 28 29 30 31              |  MEDIUM
                                   |  ● Deadline: Honours Scholarship   10 Jan · 25 days left
 ● deadline   ○ preparation task   |    [ Add to Google Calendar ]
```

- Month grid with previous/next/Today. Days with events show markers; deadlines and tasks are visually distinct, and
  high priority stands out. Clicking a day filters the list to that day; clicking again clears it.
- The list is grouped by priority. Each row: title, date, days left, link to the scholarship in "My plan", and one
  Google button whose label follows the event's state (`Add…`, `In Google Calendar ✓` + `Remove`). `Update…` is
  shown only if the automatic fix (6.6) failed.
- "Add all to Google Calendar" is the main button. It adds every event that is not in Google yet: deadlines and a
  start date for every document. Once some are added it reads "Add N new to Google Calendar", and it is disabled with
  "Everything is in Google Calendar ✓" when nothing is left.
- Events she saves later are not added by themselves; they appear with an `Add` button and raise the count.
- When access to Google was lost, one line replaces the "Connected" line: "Google Calendar disconnected. Reconnect".
  Events already in Google stay as they are.
- "Disconnect" cuts Atlas's access and always leaves the events in her Google Calendar.
- If Google is not connected, the first click on any Google button starts the connect flow (6.3). If Google is not
  configured on the server, the Google buttons and the "Continue with Google" button are not rendered at all.
- Under 850 px the list sits below the grid. Follows the existing light/dark theme variables.
- Empty state: "Save a scholarship to see its deadline here", with a button to Discover.

The sign-in dialog gets a "Continue with Google" button above the username field.

Recommended placement: a new `static/calendar.js` + `static/calendar.css`, wired into the tab switch in `app.js`.
The exact visual treatment is left to the builder, within the existing design language.

### 6.6 Writing to Google Calendar

- Target: the student's primary calendar. All-day events (`start.date`, `end.date` = next day),
  `transparency: "transparent"` so they do not block the day as busy.
- Description: the official scholarship URL and a link back to Atlas.
- Reminders on deadlines: popup reminders from the profile's `reminders` list. On an all-day event Google counts
  minutes back from 00:00 of that day, so "N days before" is sent as `N × 1440 − 540` minutes, which fires at 09:00
  N days earlier instead of at midnight. Values above Google's 40 320-minute limit (the 30-day reminder) are skipped.
  Tasks use the calendar's default reminders. **(call)**
- Event ID is deterministic: `"atlas" + sha256("<user id>:<key>").hexdigest()[:40]` (valid for Google's ID alphabet).
  Insert first; on `409` update the existing event instead, always sending `status: "confirmed"`. Google keeps a
  deleted event's ID as a cancelled event, so without that field a re-added event would stay invisible. This makes
  double clicks, retries and add-after-remove harmless. This path must be checked against the real API in the manual
  test, because faked HTTP cannot prove it.
- Atlas records each added event (6.7) with a hash of everything it sent that can change: the date, the title, the
  scholarship URL and the reminders. A different hash on the next `GET /api/calendar` means `stale`. So when she
  changes "Remind me" in her profile, or a scrape changes the official URL, the added events become stale and the next
  sync updates them. The link back to Atlas is left out of the hash because it depends on the host Atlas was opened
  from. **(call)**
- **Google mirrors Atlas, for events she added.** `POST /api/calendar/google/sync` brings Google in line with Atlas:
  every `stale` event is updated, and every recorded event whose key is no longer in her list (scholarship removed
  from her plan, document ticked as done, deadline passed for a task) is deleted from Google and from
  `calendar_events`. It never adds anything. The page calls it once each time Atlas opens for a signed-in student
  with a connected calendar, and again when the Calendar tab opens. If it changed something she sees a short notice,
  for example "2 events updated in Google Calendar".
- One sync request handles at most 25 events, the same limit and for the same reason as "add" (below): updates first,
  then removals. It answers `{"updated": n, "removed": n, "more": bool}`. The page calls it again while `more` is true
  and stops at the first failed call, so one page open never repeats an oversized request. **(call)**
- Every event description ends with a line saying dates can change and linking back to Atlas.
- Access tokens are not stored. Each request that talks to Google exchanges the refresh token for a fresh one.
- `invalid_grant` from Google (revoked, or expired — refresh tokens last 7 days while the Google app is in "Testing")
  marks the connection as needing reconnection: the unusable token is erased, the `calendar_events` rows are kept, and
  the request answers `409`. `GET /api/calendar` then reports `"connected": false, "reconnect": true` and the page
  shows the Reconnect line. After reconnecting, the sync runs and catches up.
- The rows are kept only for the same Google account. If the account she connects has a different email from the
  stored one (a reconnect or a switch; `login_hint` is only a hint), the callback deletes her `calendar_events` rows:
  those events are in the other calendar, where Atlas leaves them as it does on Disconnect, and every event shows
  `Add` again. **(call)**
- A `404`/`410` on delete counts as removed. A `404`/`410` on update means the recorded event is not in this calendar,
  so it is inserted again under the same ID.
- All Google calls go through one small module using `httpx` with a 10 s timeout, so tests can swap the transport.
- A single "add all" request handles at most 25 events; the page sends further batches. This keeps each request within
  Vercel's function time limit.

### 6.7 Data model (Alembic revision after `scout01`)

`users` — changed:

| Column | Change |
|---|---|
| `email` | new, nullable |
| `google_sub` | new, nullable, unique |

`google_tokens` — new:

| Column | Notes |
|---|---|
| `student` | PK, FK `users.id` on delete cascade |
| `email` | Google account that granted access |
| `refresh_token` | Fernet-encrypted (key in 6.9); NULL when the connection needs reconnecting |
| `scopes` | granted scope string |
| `created` | timestamp with time zone |

`calendar_events` — new:

| Column | Notes |
|---|---|
| `student` | FK `users.id` on delete cascade, part of PK |
| `key` | `d-…` / `t-…`, part of PK |
| `event_id` | Google event ID |
| `digest` | hash of what was sent: date, title, scholarship URL, reminders (6.6) |
| `synced` | timestamp with time zone |

`preview.py` must keep working on SQLite, including older preview databases. New columns follow its existing `ALTER`
pattern; no table rebuild is needed because `digest` keeps `NOT NULL` (6.2).

### 6.8 API summary

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /api/config` | none | `{"google": bool}` — whether to show Google buttons |
| `GET /api/auth/google/login` | none | Start sign-in, redirect to Google |
| `GET /api/auth/google/callback` | state + cookie | Finish sign-in or calendar connect |
| `POST /api/google/connect` | Bearer | Returns the Google consent URL for calendar access |
| `DELETE /api/google` | Bearer | Delete the stored token and `calendar_events` rows; revoke at Google (see below) |
| `GET /api/calendar` | Bearer | Events with priority and Google state |
| `POST /api/calendar/google` | Bearer | Body `{"keys":[…]}` (max 25). Adds or updates; returns per-key result |
| `POST /api/calendar/google/sync` | Bearer | Updates stale events and removes leftovers (6.6), at most 25 per request; returns counts and `more` |
| `DELETE /api/calendar/google/{key}` | Bearer | Removes that event from Google |

Disconnecting always leaves already-created events in the student's Google Calendar. If she reconnects later and
adds again, the deterministic event IDs prevent duplicates.
Google's revoke endpoint cancels the whole grant for that Google account, not only the calendar part. So on
disconnect Atlas revokes only when no other Atlas user holds a token for the same Google email; otherwise it just
deletes its own copy. After a revoke, the next Google sign-in shows the consent screen again, which is harmless.
**(call)**
Unknown or foreign keys return 404. When Google is not configured, the Google endpoints return 404.

### 6.9 Configuration

| Variable | Required | Meaning |
|---|---|---|
| `GOOGLE_CLIENT_ID` | for Google features | OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | with the ID | OAuth client secret |
| `PUBLIC_URL` | no | e.g. `https://atlas-planner-flame.vercel.app`; overrides the request-derived redirect base |

Where the client ID and secret come from **(call)**: the two environment variables if set; otherwise the `web` entry
of `credentials.json` in the project root, if that file exists; otherwise Google features are off. This lets local
runs work with the already-downloaded file and no change to `.env`. Vercel has no such file (it is gitignored), so the
two variables must be set in the Vercel project.

`.dockerignore` must list `credentials.json`, as `.gitignore` does. The Dockerfile copies the whole project into the
image, so without that line the client secret would sit in an image layer, and Docker runs, tests included, would
turn Google on by themselves. In Docker, Google is on only when the two variables are passed through `compose.yaml`.

The key that encrypts refresh tokens is derived from `JWT_SECRET` (SHA-256 with a fixed label), so there is no extra
secret to manage. Changing `JWT_SECRET` makes stored tokens unreadable, which is handled like a revoked token:
the student reconnects. **(call)**

New variables are documented in `.env.example`, `compose.yaml` (pass-through), `README.md` and, in Russian,
`docs/ATLAS_RU.md`. New dependency: `cryptography` (Fernet). No Google client libraries.

Google Cloud side: Calendar API enabled; scopes `openid`, `email`, `profile`, `calendar.events` on the Data Access
page; test users added while the app is in Testing.

## 7. Security

- `state` is signed and expires in 10 minutes; a nonce cookie binds it to the browser that started the flow.
- The Atlas token travels back in the URL fragment, which is never sent to a server, and is removed from the address
  bar immediately.
- Identity is the Google `sub`, never the email. Unverified emails are rejected.
- Refresh tokens are encrypted at rest, never returned by any endpoint and never logged.
- `credentials.json` stays gitignored and dockerignored, so it reaches neither the repository nor the Docker image,
  and is never served: it sits outside `static/`.
- `calendar.events` is the only calendar scope. Atlas never calls a read endpoint on the student's calendar.
- The connect flow takes the user ID from the signed state, not from anything the browser can alter.
- Every calendar endpoint works only on the caller's own applications and rows.

## 8. Constraints and known limits

- The Google app stays in "Testing" mode, with the product owner's own Google account as the only test user for now.
  Any other account is blocked by Google until it is added under Audience → Test users. In this mode calendar access
  expires every 7 days; the Reconnect line covers that. Publishing ("Audience → Publish app") would lift both limits
  but shows a "Google hasn't verified this app" warning for the calendar permission; that is a later decision.
- No background sync: when a deadline changes, the event in Google stays wrong until she next opens Atlas.
- Atlas does not read her calendar, so it cannot see an event she deleted in Google by hand. Atlas still shows it as
  added, and the next update of that event (a changed date, title, URL or reminder) puts it back, because updates send
  `status: "confirmed"`. To drop an event for good she uses Remove in Atlas. **(call)**
- The session token lives in `sessionStorage`, so the Google redirect must stay in the same tab.

## 9. Testing

Automated (pytest, Google faked with `httpx.MockTransport`; no network):

- Sign-in: new Google user is created; second sign-in reuses the account; username collision gets a suffix; tampered,
  expired or cookie-mismatched state is rejected; unverified email is rejected; denied consent redirects with an error.
- A Google-only account cannot log in with a password.
- Calendar events: deadlines for all saved applications; tasks match the roadmap; priority bands and sort order; done
  tasks and past deadlines excluded from the list.
- Google add: creates one event; adding again does not duplicate (409 → update with `status: "confirmed"`); remove
  tolerates 404/410; foreign keys 404; a batch above 25 keys is rejected.
- Google sync: a changed deadline is updated; events of an unsaved scholarship and of a ticked document are deleted;
  nothing new is ever added; `invalid_grant` marks the connection for reconnection, keeps the rows and returns 409;
  a changed "Remind me" list or scholarship URL makes an added event stale and the sync updates it; more than 25
  pending changes are handled 25 per request with `more` true; an update answered 404 inserts the event again.
- Reconnecting with the same Google account keeps the record and the sync catches up; connecting a different account
  clears it, so every event shows `Add` again.
- Disconnect leaves events untouched at Google and forgets them in Atlas.
- Stored refresh token is not plaintext; no endpoint returns it.
- With no Google credentials: `/api/config` says false, Google endpoints 404, the existing suite still passes. Tests
  must not pick up the real `credentials.json`; its path has to be overridable.

Manual, in a browser, locally, with the owner's test account: Google sign-in; calendar tab in light and dark theme
and on a narrow screen; add one, add all, automatic update after changing a deadline, automatic removal after
unsaving, remove then add again (the cancelled-event case), reconnect, disconnect; the events really appear in Google
Calendar with a 09:00 reminder.

After the build, the owner runs `/verify` (only the user can start it), which records the real test run in
`docs/test-results.txt`, and the `docs-consistency-checker` and `security-reviewer` agents are run before merge.

## 10. Deployment

Out of scope for the build. The work ends with a tested branch and a short checklist in `README.md` for the owner:

1. Apply the new Alembic revision to the production database (`alembic upgrade head` with the production
   `DATABASE_URL`) before the new code goes live.
2. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in the Vercel project, and optionally `PUBLIC_URL`.
3. Merge and let Vercel redeploy, then repeat the manual test on `https://atlas-planner-flame.vercel.app`.

Nothing on the live site changes until the owner does these steps.

## 11. Riskiest assumption

**"Add all" is welcome, not spam.** Four scholarships with five documents each put about 24 events into her calendar
from one click. If that feels like noise she deletes them and the feature is pointless.

Test before the build, about 30 minutes, no code: the owner takes one real saved plan and enters its deadlines and
start-preparing dates into their own Google Calendar by hand, then looks at the month view on a phone. If it is too
much, "Add all" changes to deadlines only, or to one "Start preparing" event per scholarship, before anything is
built.

First users: the owner only, for now. Classmates or examiners can be added later as Google test users.

## 12. Calls made while writing (not decided by the product owner)

1. Server-side OAuth over pre-filled links or browser-only Google sign-in (section 5).
2. A task's priority follows the date she sees, including her own override (6.4).
3. Deadline reminders come from her profile's "Remind me" list and fire at 09:00; the 30-day one is dropped because
   Google does not allow it (6.6).
4. A new Google account gets a username made from the email's first part (6.2).
5. The calendar may be connected with a different Google account than the one used to sign in (6.3).
6. Disconnect revokes at Google only when no other Atlas user shares that Google account (6.8).
7. Client ID and secret are read from environment variables, else from `credentials.json` (6.9).
8. The token-encryption key is derived from `JWT_SECRET` instead of being a separate variable (6.9).
9. An "add" request is limited to 25 events; the page sends more requests if needed (6.6).
10. A sync request has the same 25-event limit and reports `more`; the page repeats it until done (6.6).
11. An added event counts as stale when its date, title, scholarship URL or reminders change, not the Atlas link (6.6).
12. Connecting a different Google account clears the record of added events; the old calendar keeps its events (6.6).
13. An event she deleted by hand in Google can come back on its next update; Atlas does not read her calendar to find
    out (section 8).
14. Accounts created by Google sign-in get an unusable password hash instead of a NULL `digest` (6.2).

## 13. Left to the builder

- Visual details of the grid, markers and buttons.
- File and module layout on the backend (a new router module is suggested, e.g. `google.py` / `calendar_api.py`).
- Whether to verify the ID token signature against Google's keys.
- Exact error codes in `#google_error=` and their notice texts.
