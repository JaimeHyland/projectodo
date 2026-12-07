# Videos backend foundation

No frontend, media storage, YouTube network requests or scheduled jobs. The app
uses existing Django sessions, CSRF middleware and webmaster/superuser checks.
Only active managers can write. No Videos models are registered in Django admin:
all application writers must use `services.py` so publication and pin changes
share the lock order (slots 1, 2, 3, then video).

## Content and visibility

`youtube_id` accepts an 11-character ID or an HTTPS YouTube watch, shorts, live,
embed or youtu.be URL at the management boundary; only the extracted ID is stored.
Privacy-enhanced embed URLs are also accepted. Iframe markup, other hosts,
credentials, fragments and explicit ports are rejected. The backend does not
check whether the video exists, is embeddable or is available in a region.

`title_translations` requires at least one nonblank supplied title, up to 500
characters per language. `description_translations` is optional (default `{}`),
up to 20,000 characters per supplied value. These are plain text. Supported site
languages are de/en/es; none is compulsory. Updates replace each supplied map,
without generating translations or fallback values. Responses include only the
supplied variants and a `languages` array ordered de, en, es (therefore German
precedes Spanish). Future presentation must render text safely, without fallback.

Publication is a separate boolean, initially false. Publishing sets
`published_at`; repeating publication preserves it. Unpublishing clears it and
the pin. Availability dates on Video and dates on each audience rule are inclusive
Europe/Berlin days; JSON `null` means unbounded. Missing fields on PATCH are
unchanged. No expiry operation changes the publication flag.

`visible_videos(user)` checks publication and availability, then allows either
zero restriction records (public, including anonymous) or one active matching
user/group restriction. Inactive-only restrictions remain restricted. `Exists`
subqueries avoid duplicate videos before pagination. Management rights never
bypass public eligibility. User/group targets use PROTECT so deleting a target
cannot silently make content public. Creators also use PROTECT.

Saving video fields and the entire `visibility_rules` replacement list is atomic.
Omitting that list preserves rules; deliberately supplying `[]` makes the video
unrestricted. The future management UI must clearly communicate that consequence.

## Pinning and migration

`0001_initial` creates three new tables (Video, VideoVisibilityRule, VideoPinSlot),
constraints/indexes and exactly three empty numbered slots through RunPython.
It does not read or alter existing content. It must be reviewed before application
to any application database. Reversing this initial migration drops Videos data.

Only published videos can be pinned, regardless of audience or availability.
Pinning starts immediately; the optional expiry includes the selected Berlin day.
Null expiry is permanent. Automatic selection reuses the video's current slot,
otherwise the first empty/expired slot; a full active set rejects a fourth pin.
Explicit slot selection replaces that assignment. Moving a video clears its old
slot. All writers lock the three rows in numeric order within a transaction,
serializing concurrent changes. Missing seeded rows cause an explicit error,
rather than silently weakening the limit. Slots have no deletion endpoint/admin
registration, and ORM deletion is rejected by a pre-delete guard.

Unpublish/delete services clear both the assignment and expiry. Public queries
filter visibility before ordering by active pin first, publication time descending,
then UUID descending; slot number is not a display rank. Restricted/unavailable
pins still occupy slots but are absent from ineligible viewers' results.

## API

All responses are private/no-store. Lists have 20 unique videos per page and
include `videos`, `page`, `pages`, `count`. Public objects omit audience and creator
information. Management detail is also the backend preview of drafts/restrictions.

- `GET /api/videos/` and `GET /api/videos/<uuid>/`: public eligibility, including
  for administrators; an inaccessible detail returns 404. Listing sets CSRF cookie.
- `GET/POST /api/videos/admin/`: list/create; optional list status
  `all`, `draft`, `published`; GET also sets CSRF cookie for management clients.
- `GET/PATCH/DELETE /api/videos/admin/<uuid>/`: inspect, atomically update, delete.
- `POST /api/videos/admin/<uuid>/actions/`: `action` is publish, unpublish, pin or
  unpin; pin optionally accepts `slot` (1..3) and `expires_on` (ISO date or null).
- `GET /api/videos/admin/audience-options/`: minimal user IDs/usernames and
  dynamic group IDs/names; no hardcoded audience roles or group editing.

Create/PATCH fields: `youtube_id`, `title_translations`,
`description_translations`, `published`, `available_from`, `available_until`,
`visibility_rules`. Each rule contains exactly one non-null `user_id`/`group_id`
and optional `starts_on`/`ends_on`. Publication can be combined with audience
updates in the same PATCH. All management endpoints require active webmaster or
superuser permissions; all mutations require session CSRF and JSON where a body
is accepted. Unknown fields are rejected. Bodies are limited to 256 KiB and rule
replacement lists to 500 entries. Metadata and audience contents are not reflected
in validation errors.

## Isolated verification

`videos.settings_tests` imports neither application settings nor .env. It connects
only to the existing disposable cluster on 127.0.0.1:55439, maintenance database
postgres. Django creates/drops `test_projectodo_videos`; no application migrations
are applied. Start that disposable cluster explicitly if needed, following the
Guestbook test setup, and stop it if started solely for the test run.

From the repository root:

```powershell
backend/.venv/Scripts/python.exe backend/manage.py test videos --settings=videos.settings_tests --noinput -v 1
backend/.venv/Scripts/python.exe backend/manage.py check --settings=videos.settings_tests
backend/.venv/Scripts/python.exe backend/manage.py makemigrations videos --settings=videos.settings_tests --check --dry-run
```

Tests cover publication, Berlin date boundaries, audience OR/overlaps, unique
pagination, target protection, translations, URL validation, API sessions/CSRF,
permanent slots, expiry/replacement, ordering, and PostgreSQL contention. A
separate-connection reader test verifies no temporary public exposure while
replacing restrictions. Concurrency tests must run on PostgreSQL, not SQLite.
