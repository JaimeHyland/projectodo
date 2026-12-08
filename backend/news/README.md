# News

Self-contained Django News app with the existing session/CSRF and active
webmaster/superuser permission checks. Uploads reuse existing CMS storage and
image preparation; no generic CMS, remote image fetching or jobs are added.
Guestbook, Videos and Press are unchanged.

## Persistence and dates

`0001_initial` creates NewsArticle, NewsImage and NewsPinSlot and seeds three
empty permanent slots numbered 1–3. Existing application records are untouched.
Reversing the initial migration removes News data. Review/apply it to the intended
development database separately; verification uses only a disposable test DB.

Headline, optional subheadline and body are independent de/en/es maps. At least
one headline is required; incomplete/draft bodies are allowed. There is no stored
teaser: the UI derives it from the selected subheadline. Missing translations
are never replaced by another language. Interface strings are translated separately.

`published` is explicit and initially false. `published_at` is set on publication,
preserved when publishing again and cleared on unpublication. Public eligibility
also requires the inclusive Berlin `available_from`/`available_until` period.
Null means unbounded. Dates never automatically change the publication flag.

All management writers must use services.py: lock slots 1–3, then the article.
Article, complete image list and pin changes are one atomic save. Pin periods
must be wholly inside publication periods; a bounded publication end cannot
contain an unbounded pin end. Model validation independently checks containment
on pin records, and service validation also checks existing pins when an article
period changes. Simple date/order/image/slot rules also have DB constraints;
cross-table containment is validated under transactional locks.

Future pins reserve slots immediately but affect ordering only on their active
dates. Allocation reuses the article's current slot or the first empty/expired
slot. A full reserved set requires explicit replacement. New past-expiry pins
are rejected; unchanged historical assignments may be preserved while editing
metadata. Unpublishing/deleting clears the pin and its dates. Slots cannot be
deleted through the ORM and have no administration deletion endpoint. Public
ordering is active pin first, then descending creation time and UUID; slot number
is not a display rank. Expiry is calculated at read time.

Images use a relational child table: legal numbers 1–3 plus unique article/number
enforce at most three; a conditional unique constraint enforces one collapsed
image. External URLs are HTTPS, with no credentials. Administrators may also POST
multipart `image` files to `/api/news/admin/image/`, using session authentication
and CSRF. Shared `prepare_image()` validates JPEG/PNG/WebP (5 MiB, 20 megapixels),
corrects orientation and produces JPEGs in `cms` storage under `news/`.
Production uses the existing S3 `cms-images/` prefix. Local development returns
absolute loopback HTTP URLs under `/cms-media/news/`; only this generated path
format is additionally accepted while DEBUG is true. No migration is needed.
Uploads fill the form URL; article saving attaches them. Replacing/removing image
entries or cancelling an edit does not delete stored files, following existing
CMS retention conventions. Alt maps, position, alignment and collapsed selection
remain independent. External images are never fetched by the backend.

## Rich text and rendering

News has its own nh3 allowlist for paragraphs, headings (h2/h3), emphasis, lists,
quotations and HTTP(S) links. It strips embedded images, unsafe HTML, scripts,
event handlers and arbitrary styles/classes. Input and cleaned output are limited
to 100,000 UTF-8 bytes per language, independently of Guestbook limits. Bodies
are sanitised on write and again on API read, including management previews.

The API supplies balanced HTML halves at the nearest complete top-level block
boundary to the midpoint. Middle images are inserted there; a single unsplittable
block stays intact. The UI never cuts raw HTML strings. Top/bottom images frame
the body. Native responsive images preserve intrinsic aspect ratios and shrink
below normal sizes on narrow screens. Only the selected image appears collapsed;
expansion replaces it with the complete image set. Original links appear only
at the expanded article's bottom, separately from the non-clickable images.

Teaser and article have independent keyboard-operable buttons with expanded-state
and controlled-region attributes. The teaser is an excerpt of the subheadline;
opening it does not open the body. Management previews open the full body by
default. Save unpublished to preview safely before publishing.

## Endpoints

- GET `/api/news/`: 20-item public listing with `articles`, `page`, `pages`, `count`.
- GET `/api/news/<uuid>/`: publicly eligible detail, otherwise 404.
- GET/POST `/api/news/admin/`: list/create; optional status all/draft/published.
- GET/PATCH/DELETE `/api/news/admin/<uuid>/`: inspect/update/delete.
- POST `/api/news/admin/<uuid>/actions/`: publish, unpublish, unpin, or pin with
  optional `slot`, `starts_on`, `ends_on`.

Management requires an active webmaster/superuser; every mutation requires CSRF.
JSON fields: headline_translations, subheadline_translations, body_translations,
published, available_from, available_until, images, pin. Omitted PATCH fields
stay unchanged. Image entries contain url, alt_translations, position, alignment,
collapsed; the whole array replaces existing images. Pin contains enabled, slot
(null/1/2/3), starts_on and ends_on. Dates are YYYY-MM-DD or null. Bodies are
limited to 1 MiB per request. Responses are private/no-store. API errors are
stable codes translated by the frontend. No News models are registered in Django
admin: the dashboard/API services preserve the transactional invariants.

## Verification

`news.settings_tests` imports no application settings or .env, and uses only
127.0.0.1:55439 (the existing disposable cluster). Django creates and drops
test_projectodo_news. Start that cluster if needed and stop it if started solely
for this run. Never use application/production settings for these test commands.

```powershell
backend/.venv/Scripts/python.exe backend/manage.py test news --settings=news.settings_tests --noinput -v 1
backend/.venv/Scripts/python.exe backend/manage.py check --settings=news.settings_tests
backend/.venv/Scripts/python.exe backend/manage.py makemigrations news --settings=news.settings_tests --check --dry-run
npm.cmd run test:news
npx.cmd tsc --noEmit --incremental false
```
