This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Contact form configuration

The Contact page posts JSON through the existing Next.js `/api/` rewrite to
Django's `/api/contact/`, using the existing CSRF endpoint/cookie. Name, email,
subject and message are required (limits: 100, 254, 200 and 5000 characters).
The current contact destination is `info@projectodo.de`. Contact mail uses the
SMTP mailbox as its sender and the visitor's email as Reply-To.

Add these **only to `backend/.env` locally**, with the working contact mailbox
credentials from jaime-hyland.com. Set the same variables in the Django backend's
production environment (Heroku config vars) before using the production form:

```dotenv
CONTACT_EMAIL_HOST=smtp.strato.de
CONTACT_EMAIL_PORT=587
CONTACT_EMAIL_USE_TLS=True
CONTACT_EMAIL_HOST_USER=your-full-mailbox-address
CONTACT_EMAIL_HOST_PASSWORD=your-mailbox-password
CONTACT_EMAIL_TIMEOUT=5
CONTACT_EMAIL_RECIPIENT=info@projectodo.de
CONTACT_TRUSTED_PROXY_HOPS=0
```

Only the contact username and password have no usable defaults. Do not copy
them into frontend variables. `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
`DEFAULT_FROM_EMAIL` and authentication mail behavior remain unchanged.
Contact mail always requires STARTTLS and certificate/hostname verification,
including Windows development. Timeout must be greater than zero and at most
10 seconds (default 5 seconds per SMTP socket operation). Browser requests also
have finite timeouts. A timeout after SMTP acceptance can leave delivery status
uncertain; the error message therefore says the send could not be confirmed.
Success means SMTP acceptance, not proof of final inbox delivery.

Run `python manage.py migrate` in the backend before submitting locally. The
existing Heroku release command runs migrations on deployment. No deployment
is needed to configure local development. No new frontend secrets are needed;
the existing `NEXT_PUBLIC_API_BASE_URL` must still point at the Django backend.

Rate limiting allows five valid attempts per IP per ten-minute window, including
failed SMTP attempts. Counters live in the shared database, with PostgreSQL row
locks to serialize concurrent requests across workers/instances. All instances
must share the database and Django secret key. SQLite is suitable for sequential
local checks, not concurrent production enforcement. Expired other-IP counters
are removed on subsequent submissions; only keyed IP digests/counters are stored,
never message contents. Honeypot submissions are silently accepted without mail.

**Proxy configuration:** the safe default `CONTACT_TRUSTED_PROXY_HOPS=0` ignores
forwarded headers and uses the immediate peer IP. Through a proxy this can group
visitors into a shared limit. Before production, verify how Vercel's Next.js
rewrite and Heroku append `X-Forwarded-For`, then set the exact number of trusted
appended hops: 1 for a direct browser-to-Heroku request, or 2 only if the verified
Vercel-to-Heroku chain appends both client and proxy IPs. The limiter selects that
entry counting from the right. Do not trust an arbitrary leftmost header or set
more hops than the enforced proxy chain: clients can spoof earlier entries.
If the chain cannot be verified, keep 0 (conservative shared limit) or configure
a trusted ingress that replaces incoming forwarding headers. This must be
checked in the actual deployment; local tests cannot verify that platform chain.
See [Heroku's forwarding-header documentation](https://devcenter.heroku.com/articles/http-routing#heroku-headers).

Focused checks (all mail mocked; never send test email):
`python manage.py test core.tests_contact` and
`npx playwright test --config playwright.contact.config.ts`.

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.

## Main-page CMS

The fixed [content catalogue](backend/core/cms_catalogue.json) records all 99
editable fields, their stable identifiers, page/section, JSON paths, source files,
initial English/German/Spanish values and actual displayed image paths.
It is also the backend allowlist. Array positions are fixed paragraph slots;
home cards are matched by their existing IDs because locale ordering differs.
This editor changes values, not page structure, links or application behaviour.

| Page | Fields | Content |
| --- | ---: | --- |
| Home | 12 | Title, intro, claim, image/alt, visible lessons/bands cards and their link text |
| Lessons | 14 | Title, headline, intro, benefits, venue heading and contact block |
| Bands | 1 | Public listing title |
| Production | 6 | Title, image/alt, paragraphs and highlight |
| Technical | 5 | Title, image/alt and paragraphs |
| Contact | 10 | Title, business/person, address and contact values |
| Privacy | 31 | Title, date, introduction, headings, paragraphs, lists and link text |
| Legal notice | 18 | Title, headings, address/legal text and link text |
| Lesson pages / Band pages | 1 each | Existing public placeholder titles |

Header/footer/navigation, contact-field labels, course controls, loading/error
messages, authentication, news, press and guestbook remain in JSON. Existing
band/course data and editors are unchanged. Hidden production/technical home
cards and unused placeholder descriptions are not imported. Link targets remain
in code/JSON. Text is rendered through React, without HTML interpretation.

The actual initial images are `/guitarist.jpg`, `/produktion.jpg` and
`/technik.jpg`. Production/technical JSON contains older `/uploads/images/...`
paths; the catalogue preserves those source values for reference but import and
fallback use the paths the frontend actually displayed.

### Initialise an intended database

From the repository root, first inspect the active connection without exposing
credentials. Verify the reported database before running migration/import:

```powershell
backend/.venv/Scripts/python.exe backend/manage.py shell -c "from django.conf import settings; print({k: settings.DATABASES['default'].get(k) for k in ('ENGINE', 'HOST', 'PORT', 'NAME')})"
backend/.venv/Scripts/python.exe backend/manage.py migrate core
backend/.venv/Scripts/python.exe backend/manage.py init_page_content --messages-dir src/messages
```

`core.0001_pagecontent` creates `PageContent` with a unique identifier/locale pair.
The atomic importer reads only approved fields from the current message files,
uses actual displayed paths for images, and creates missing records only.
Re-running it preserves every existing edit, including intentionally blank text.
An unreadable/missing source or invalid field rolls back the whole import.
The command defaults to this checkout's `src/messages`; backend-only deployment
packages must include those source resources or supply `--messages-dir` explicitly.
Database connection settings are unchanged. Existing deployment release scripts
already run Django migrations; review the target before deploying.

### Edit content

Sign in as an existing superuser or a member of `webmaster`, open
`/[locale]/admin-dashboard/`, and expand **Website content** (translated in DE/ES).
Select a page, section/field and language, edit the text, and save. Drafts survive
switching fields/languages while the editor is open; save before closing it or
navigating away. Missing translations are identified separately from saved blank
values. Saving blank text intentionally displays no text. Missing records use the
same-language JSON value; backend failures also use existing JSON content.

Image fields show the current image (or initial fallback). Choosing an upload
validates and saves it immediately for the selected language. Image URLs/storage
keys cannot be submitted as arbitrary text. Uploads accept decoded JPEG, PNG and
WebP up to 5 MiB and 20 million pixels. Filenames/MIME types are not trusted.
Images are oriented and re-encoded to JPEG with metadata/animation removed and a
random filename. The database reference changes only after storage succeeds.
Failures retain the current reference; replaced files are retained because other
records may still reference them. No automatic deletion/cleanup job is installed.

Administrative list, text update and upload endpoints under `/api/content/admin/`
enforce the existing superuser/webmaster policy. Session authentication and CSRF
remain required. Public `/api/content/public/<page>/<locale>/` exposes only
catalogued public fields. Public pages fetch once per page/locale per server render,
with a 3-second timeout, and preserve stored blanks. Image dimensions/layout remain
in the existing components. Uploaded images bypass Next's image optimizer and use
the public storage URL directly.

### Image storage and deployment

With `DJANGO_DEBUG=True`, uploads use ignored `backend/cms-media/`, served by
Django at `/cms-media/`. Next rewrites that path to the configured backend.
Production (`DJANGO_DEBUG=False`) uses the existing S3 credentials, bucket and
region through the separate `cms` storage alias and `cms-images/` prefix. It does
not use the Heroku filesystem or write into collected static files.

Read-only AWS inspection on 15 October 2026 confirmed the existing bucket's region
is `eu-north-1`, ownership is `BucketOwnerEnforced`, and its policy permits public
`s3:GetObject` on all bucket objects, including `cms-images/`. Public-access-block
flags were all false. No bucket policy, IAM policy or object was changed.
IAM policy simulation returned `AccessDenied`: production write permissions have
**not** been verified, and no production upload test was performed.

Before enabling production use, have the AWS administrator verify backend
`s3:PutObject` and `s3:GetObject` permission restricted to
`arn:aws:s3:::<existing-bucket>/cms-images/*`, plus `s3:DeleteObject` on that prefix
for cleaning a new upload after a failed database save. Public users need read
access only; do not grant public writes. Existing static-file permissions must
remain intact. No object ACLs are sent, matching bucket-owner-enforced ownership.
Existing `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`
and `AWS_S3_REGION_NAME` settings are reused. Confirm the bucket region matches
the configured region. Browser uploads go through the Django API, so direct
browser-to-S3 upload credentials/CORS permissions are unnecessary.

Frontend deployments need `API_BASE_URL` (server) and
`NEXT_PUBLIC_API_BASE_URL` (existing browser rewrites) pointing at the intended
backend. Include the catalogue JSON in the frontend build as well as backend
deployment. No new runtime dependency is introduced.

Implementation files: `backend/core/models.py`, `cms.py`, `cms_catalogue.json`,
`views.py`, `urls.py`, `management/commands/init_page_content.py`,
`migrations/0001_pagecontent.py` and `tests.py`; backend project settings/routes;
`src/lib/page-content.ts` and `page-content-values.ts`; the ten catalogued public
`page.tsx` files; dashboard `page.tsx` and `PageContentEditor.tsx`; the three
admin-dashboard message files; `next.config.ts` and `.gitignore`; and
`playwright.cms.config.ts`, `tests/cms.spec.ts`, `tests/fixtures/cms-backend.mjs`.

### Focused checks

```powershell
backend/.venv/Scripts/python.exe backend/manage.py check
backend/.venv/Scripts/python.exe backend/manage.py makemigrations core --check --dry-run
backend/.venv/Scripts/python.exe backend/manage.py test core
node node_modules/typescript/bin/tsc --noEmit --incremental false
node node_modules/@playwright/test/cli.js test --config playwright.cms.config.ts
```

Django tests create a separate test database using the active environment's test
target. Verify that target first; never reuse/reset an existing database with
unknown contents. Browser tests launch an isolated mock backend on port 8125 and
Next on port 3102; they do not contact a real application database or S3.

Implementation validation: 13 Django tests passed; nine browser scenarios passed
across focused runs, including all ten public page integrations, locale/blank/
fallback handling, editor saves, upload feedback and frontend access denial.
Django system checks, migration consistency, TypeScript, ESLint on changed
frontend files, Flake8 on CMS Python files and `git diff --check` passed.
The editor screenshot was visually reviewed. Application-database migrations and
initial import were not run; tests alone migrated/seeded a newly created test
database, which the Django runner removed. Deployment and production S3 writes
remain unverified.

## Enhanced band pages

Band pages support a validated hex background, photograph with localized captions
and alternative text, upcoming gigs with decimal euro ticket prices and optional
native audio/video players. Band listing descriptions, page descriptions, gig
venues and ticket-price descriptions now have independent `en`/`de`/`es` values.
Existing shared text remains unchanged as a fallback until a translation is
provided. Blank description translations intentionally display no description;
provided venue/ticket-label translations must be non-empty. Text remains escaped,
not interpreted as HTML.

Use the existing dashboard's band webpage builder. Its Content language selector
edits the band listing description, page description and photo text separately for
each language. The existing band-table description field also edits the dashboard's
current language. Save a new page before uploading its photograph. Uploads save
immediately; other page fields use Save.

The same page now includes a customer-facing **Gigs and ticket prices** editor.
Customers can list, add, edit and delete gigs, switch the gig language, enter venue
and ticket descriptions in each language, add/remove price rows and save. Each gig
requires a date, Berlin-local start time, venue, existing city field and at least
one ticket price. Price rows accept non-negative euro amounts with at most two
decimal places. Removing a price takes effect when the gig is saved; deleting a
gig requires confirmation. Validation failures leave the draft visible. Each save
validates the whole gig/price list and commits it atomically. Price IDs are checked
against their parent gig; gigs cannot be moved to another band through these APIs.

There is no Django-admin link or staff-account requirement in this customer
workflow. Access uses the existing site dashboard role (superuser or webmaster).
The backend retains its existing band-page permission policy, including the band
leader, together with session authentication and CSRF. Optional Django staff tools
remain available separately. No new authentication mechanism is introduced.

Gig schedules use `Europe/Berlin` without changing Django's existing global UTC
configuration. Local times missing or ambiguous at daylight-saving transitions
are rejected; select an unambiguous scheduled time. Public responses exclude gigs
that have already started, lack a start time, or have no ticket prices, and order
the remainder chronologically. The browser also filters expired gigs and removes
them at their start time without a reload. Dates/times and euros use the selected
locale. An empty upcoming list has no section or placeholder message.

### Migration and existing files

`bands/migrations/0002_band_page_extras.py` adds the nullable legacy start time,
localized image fields, media URLs and `BandTicketPrice`, validates the existing
colour fields, and switches main photographs to the existing CMS storage alias.
It preserves band/gig records and does not invent legacy times or prices.
Review existing gigs and enter their times/prices before they can appear publicly.

`bands/migrations/0003_multilingual_band_gigs.py` adds the four translation maps
for band/page descriptions, venues and ticket labels. It does not overwrite or
remove legacy text, invent translations, or alter existing gigs/prices. The
migration command below applies both pending band migrations when necessary.

After verifying the intended database, deploy the backend migration before the
frontend update:

```powershell
backend/.venv/Scripts/python.exe backend/manage.py migrate bands
```

No application/production migration or deployment was performed during this work.
Existing release scripts may run migrations when you later deploy.

Photographs reuse the shared CMS image validator: decoded JPEG/PNG/WebP, at most
5 MiB and 20 megapixels, orientation corrected, metadata removed, JPEG re-encoded
and randomly named. Failed replacements retain the previous reference; existing
files are not deleted. Local storage is `backend/cms-media/bands/main/`; production
uses the existing S3 bucket's `cms-images/bands/main/` prefix. Verify the existing
CMS backend read/write/delete IAM permissions; production uploads were not tested.
No new environment variables or dependencies are required.

If existing `BandPage.main_image` files were stored using Django's former default
storage, copy them into the CMS storage before deployment, retaining their relative
`bands/main/...` names. The migration preserves database paths but does not copy or
delete files. Keep originals until the migrated photographs have been verified.
Gallery-image storage is unchanged.

### Media hosting

Large audio/video uploads are deliberately not introduced. Supply public, direct
HTTPS file URLs: audio `.mp3`, `.m4a`, `.ogg`, `.wav`; video `.mp4`, `.webm`; optional
video captions `.vtt`. Embed pages, scripts, credentials in URLs and other formats
are rejected. The host must return suitable media MIME types and support normal
browser playback/seeking. Spoken video should include a WebVTT caption track;
cross-origin video and caption hosts must allow anonymous CORS when using captions.
One optional caption track belongs to the configured video; image captions remain
independently multilingual. Players have native controls, no autoplay and
`preload="none"`; unavailable media displays a localized message. Media files stay
on their host, outside the relational database.

### Band-page validation

```powershell
backend/.venv/Scripts/python.exe backend/manage.py check
backend/.venv/Scripts/python.exe backend/manage.py makemigrations bands --check --dry-run
backend/.venv/Scripts/python.exe backend/manage.py test bands
node node_modules/typescript/bin/tsc --noEmit --incremental false
node node_modules/@playwright/test/cli.js test --config playwright.band-pages.config.ts
```

Band tests and the shared CMS tests were run on a newly created
`test_projectodo_local` database after confirming the active application target was
local PostgreSQL `projectodo_local` at `127.0.0.1:5433` and that the test database
did not already exist. The runner removed its test database afterwards.
All 22 band tests passed, including the new translation and customer gig API
coverage; the updated Django-admin form preservation check also passed separately.
All ten browser scenarios passed, covering localized descriptions/venues/prices,
legacy and blank text, customer gig/price creation, editing, removal, confirmed
deletion and failed-save feedback. The mobile gig editor screenshot was reviewed.
TypeScript, changed-file ESLint, targeted Flake8, Django checks, migration
consistency and whitespace checks passed.

A previously identified unrelated CMS rollback test still references the obsolete
`messages_dir` argument of the seed-based importer; this work did not change it.
Browser tests use an isolated mock backend on port 8126 and Next on port 3103.
No application/production migration, deployment, staging or commit was performed.
