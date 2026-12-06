# Guestbook

The public Guestbook and webmaster dashboard use the existing Django sessions,
CSRF middleware and Next.js API rewrite. A small Tiptap editor offers bold, italic,
underline, paragraphs/line breaks, lists, HTTP/HTTPS links and undo/redo. Toolbar
icons have translated labels and tooltips. Links are created or edited in a modal
with marker text and a URL. A lazily loaded emoji-picker-react picker offers native
emoji, search, categories, skin tones and recents. Unsupported StarterKit features
are disabled. The English, German and Spanish interfaces use the existing
Guestbook message files; greetings remain in their original language.

## Submission and moderation

Only active authenticated users can submit. Text must contain non-whitespace
characters, contain no NUL and fit 2,000 visible grapheme clusters. Submissions always start
PENDING. Public listings contain only PUBLISHED entries and show usernames,
not email addresses. Lists contain 20 entries per page, with active pins first,
then descending creation time and UUID as a stable tie breaker.

Only active webmasters and superusers may list pending entries, publish, leave
pending, unpublish, delete or pin/unpin. The existing admin
dashboard embeds these controls behind its server authorization. Rejection still
uses the existing Delete control; explicit rejection semantics are deferred.

## Limits, pinning and transactions

Five accepted submissions per account are allowed in a rolling ten-minute window.
Ten entries per account can remain pending. Accepted timestamps survive greeting
deletion/moderation, and old timestamps expire lazily. The pending cap also applies
to unpublishing for now; changing this behaviour is a separate task.

The three seeded pin slots have legal primary keys 1, 2 and 3 and unique entry
assignments. Pinning requires a published entry. Automatic allocation, explicit
slot selection/replacement and inclusive expiry dates in Europe/Berlin remain.
A blank date means permanent. Expiry is calculated on read without a scheduled job.

All writers use services.py. Submission locks the author then the user-limit row;
locking the author also serializes first-ever submissions. Moderation/pinning
locks all three slots in numeric order, then author and entry. Keep this lock
order when composing services. Account deletion remains protected while greetings
reference the author; changing that policy is deferred.

## API

Endpoints live under /api/guestbook/:

- GET entries/: published-only paginated listing; sets the CSRF cookie.
- POST entries/: active authenticated user and CSRF required; application/json
  with exactly one field, text, containing HTML. Maximum body size is 128 KiB;
  this separate resource limit bounds markup/URLs without counting them as visible
  text. Returns 201 and PENDING.
- GET admin/: webmaster-only listing, with ALL/PENDING/PUBLISHED status filter.
- POST admin/<entry UUID>/: webmaster-only, CSRF-protected JSON actions publish,
  pending, unpublish, delete, pin and unpin. Pin accepts an
  optional slot (1-3) and expires_on (YYYY-MM-DD or null).

Public fields: id, username, text, created_at and is_pinned. The admin response
also includes status, pin_slot and pin_expires_on. Responses are private/no-store and
vary on Cookie. Error codes are translated by the frontend.

## HTML safety and character counting

Django's content.py sanitizes every submission with nh3 before storage. Its fixed
allowlist is p, br, strong, em, u, ul, ol, li and a. Only href is accepted from a
link; only absolute HTTP/HTTPS addresses are retained. The sanitizer supplies
noopener/noreferrer/nofollow. Styles, handlers, arbitrary attributes and embedded
content are discarded. Scripts and other executable/container content are removed
with their contents. Sanitizing a cleaned greeting is idempotent.

Both public and webmaster API responses sanitize rich text again. The frontend
renders only this API-provided HTML. Existing rows have text_is_html=False and are
escaped before display, with literal line breaks preserved; their angle brackets
are never interpreted as formatting. New service-created greetings set the flag
to True. Do not guess content type from its text or pass draft HTML to the renderer.


Python regex's Unicode grapheme matching and the browser's Intl.Segmenter count
user-perceived characters, including combining marks, flags and joined emoji.
The counter and server both treat paragraph/list boundaries as one newline and
omit trailing structural newlines. Tags/attributes do not count. Empty/whitespace
or formatting-only greetings are rejected after sanitizing. The server independently
enforces the limit; the counter is only a usability aid. A separate 128 KiB bound
also applies to input and sanitized HTML. Very large combining sequences or URLs
can hit that resource bound despite having few visible characters.

## Pending moderation count

The existing Guestbook moderation section shows the global pending total, including
zero, as its translated title followed by (N). The dashboard obtains the initial
count server-side only after checking administrator access. The protected
GET admin/pending-count/ endpoint uses a database COUNT filtered to PENDING.
No separate counter, model, event system, scheduler or worker is used.

The admin listing and successful moderation actions also return pending_count.
The client updates the existing heading after actions and listing refreshes,
including publish, delete and unpublish. Filters and pagination do not change the
global total. A server refresh supplies a fresh count. If the count request fails,
the heading omits the unknown count; opening moderation can recover it from the
listing. It never substitutes a misleading zero.

Pending counts require the same active webmaster/superuser permission as moderation.
Public listings and submission responses never contain pending counts. Guestbook
submission, publication and deletion send no email. Shared mail configuration and
other application mail features are unchanged.

## Models and migrations

The migration chain creates GuestbookEntry, GuestbookPinSlot (including expiry),
and GuestbookUserLimit (accepted
submission timestamps only), plus their indexes/constraints. RunPython seeds the
three pin slots using the active migration connection. PostgreSQL is required
for ArrayField and the tested row-locking behaviour.

0002_rich_text adds the compatibility flag, removes the old markup-length validator
and expands the database's stored-content length constraint. The visible-text
limit is enforced by the service, not a SQL string-length check. Existing text is
not rewritten. Applying this migration does not reset Guestbook data.

0003_remove_email_notifications removes the four obsolete delivery metadata fields
and their status constraint. The applied migration history is retained to preserve
local greetings and pin assignments. No database or table reset is required.
Apply only Guestbook migrations after confirming projectodo_local at
127.0.0.1:5433. Never apply local verification procedures to a deployed/shared DB.

## Focused verification

Run the link and list helper tests from the repository root with
`npm run test:guestbook`. They run without a browser or database and emit no
compiled files. TypeScript checking remains a separate `npx tsc --noEmit --incremental false`
step. Playwright excludes these Node test files from browser-test discovery.

Isolated settings import no application settings or .env. They use the disposable
loopback PostgreSQL cluster at 127.0.0.1:55439 (maintenance database postgres).
Django creates/drops test_projectodo_guestbook_stage1. Never point these settings
at an application or shared cluster. The ignored cluster directory is
backend/.local-postgres/guestbook-stage1-test/data; start it explicitly with
-h 127.0.0.1 -p 55439 and stop it after testing if started for that run.

From the repository root:

```powershell
backend/.venv/Scripts/python.exe backend/manage.py test guestbook --settings=guestbook.settings_tests --noinput -v 1
backend/.venv/Scripts/python.exe backend/manage.py makemigrations guestbook --settings=guestbook.settings_tests --check --dry-run
npx eslint src/components/Guestbook.tsx src/components/GuestbookModeration.tsx
npx tsc --noEmit --incremental false
npx playwright test --config playwright.guestbook.config.ts
```

Existing tests cover sessions/CSRF, API response shapes, validation/quotas,
moderation, ordering, pin constraints/expiry/replacement/concurrency, account
protection, sanitization/idempotence, Unicode limits, legacy display, private pending
counts and the absence of email on submit/publish/delete. Browser tests use an isolated loopback fixture
with the real sanitizer, in-memory entries and no database or mail. They exercise
the editor, links, history, translations, mobile width, executable-content removal
and dashboard counts after moderation and reloads. No real email is sent. Translation text corrections, explicit rejection semantics, pending-cap
moderation changes, pin simplification and account
deletion behaviour remain separate tasks.
