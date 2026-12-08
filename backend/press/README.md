# Press

Self-contained release section. UI: `/en/press`, `/de/press`, `/es/press`;
management and localized boilerplates live in the existing admin dashboard.
The dashboard section is named “Press releases”. Standard boilerplate editors are
mounted only when the discreet, initially collapsed “Press settings” section opens.
Categories are simple release text fields, with filters derived from accessible
releases. No tagging, pinning, distribution or shared content framework.

## Content and access

Each release is a single EN/DE/ES document. A UUID `release_group` connects
equivalents; `(release_group, locale)` is unique. Missing equivalents are omitted,
never replaced with another language. Issue date controls newest-first ordering.

Only active authenticated Press-group members, webmasters and superusers have
access. Managers see drafts and all display periods. Other Press members require
`published=true` and an inclusive Europe/Berlin display period; null boundaries
are unbounded. Backend list, detail, equivalents, category options, photo and PDF
views all enforce these rules. Mutations require manager rights and session CSRF.
Responses use `private, no-store` and `Vary: Cookie`.

Embargo is an independent timestamp, never a publication/access switch. The API
accepts Berlin wall time (`YYYY-MM-DDTHH:mm[:ss]`) or the same time with an explicit
Berlin offset. Nonexistent DST times are rejected; ambiguous times require an
explicit matching offset. The UI preserves existing offsets until the timestamp
is edited and asks for a time outside the repeated hour for new ambiguous values.
The prominent notice includes seconds/timezone and expires while the page is open,
using the server timestamp as its clock reference.

Rich text uses a Press-specific Tiptap component and nh3 policy following News
conventions. Bodies are sanitized on write and read, limited to 100,000 UTF-8 bytes,
and must contain text. Embedded images, scripts and arbitrary styling are removed.
Press contacts are plain text. Headline/subheadline/dateline/category limits are
500/2000/250/150 characters; contact limit is 10,000 UTF-8 bytes.

Standard boilerplates are maintained independently for EN/DE/ES. Drafts show the
current standard. First publication captures a snapshot, even if inclusion is
disabled; subsequent standard edits and unpublish/republish retain that snapshot.
An empty snapshot remains empty. Inclusion can be toggled without replacing it.
The language becomes immutable after first publication to keep its snapshot in the
correct language. Create a separate release to add a translation.

## Private files and PDF

Development photos use ignored `backend/.press-private/`, outside all media/static
routes. Production must set `PRESS_PRIVATE_BUCKET_NAME` to a **separate private S3
bucket**, enable Block Public Access, and grant the backend identity object
read/write/delete access. Do not add a public bucket policy, public CDN or direct
web-server route. The storage backend rejects an absent bucket or the existing CMS
bucket, and deliberately has no URL method. No cloud resources are created by this
feature; production configuration has not been tested or accessed.

Photos accept original JPEG/PNG/WebP bytes, up to 5 MiB and 20 megapixels. Pillow
validates format, integrity and decoded dimensions, without re-encoding. EXIF and
other original metadata are retained. The API never exposes storage keys; uploaded
photos are streamed through authenticated views, both inline and as attachments.
Storage keys are generated UUIDs. Removing/replacing an upload or deleting its
release removes its stored object after DB commit. Cleanup failures are logged;
there is no background cleanup service. Unregistered models must be written through
the services rather than Django admin or direct ORM mutation.

External HTTPS photo URLs are links only: Projectodo never fetches them and cannot
protect the external destination. Administrators must choose appropriate links.

PDFs use ReportLab 4.5.1, compatible with the existing Pillow pin. They are generated
on demand after authorization and never stored at a public URL. They use the saved
release, effective boilerplate snapshot and current embargo status, so edits or
embargo expiry cannot leave a cached PDF stale. `pdf.py` contains a small A4 template
with Projectodo heading, page numbers and ReportLab's bundled Vera fonts; no browser
service, remote asset fetches or final watermark design. Accented EN/DE/ES text is
supported; the bundled fonts are not a full emoji/non-Latin font system. Photographs
remain separate links and are not laid out in the PDF.

## Endpoints

- `GET /api/press/`: 20-item listing, newest issue date first. Optional `locale`,
  `q` (headline/subheadline), `category`, `page`. Managers may omit locale to see all.
- `GET /api/press/<uuid>/`: accessible release, safe HTML, effective boilerplate,
  accessible equivalent-language links and protected photo/PDF links.
- `GET /api/press/<uuid>/pdf/`: freshly generated attachment.
- `GET /api/press/<uuid>/photos/<uuid>/`: original attachment; `?inline=1` views it.
- `POST /api/press/admin/`: create. A missing group UUID creates a new group.
- `PATCH/DELETE /api/press/admin/<uuid>/`: update/delete.
- `GET/PUT /api/press/admin/boilerplates/`: read standards or save `{locale, body}`.
- `POST /api/press/admin/<uuid>/photos/`: multipart `image`, optional `label`, or
  JSON `{external_url, label}`. Save the release first.
- `POST/DELETE /api/press/admin/<uuid>/photos/<uuid>/`: replace/remove.

## Migration and checks

`0001_initial` creates three Press tables and seeds EN/DE/ES empty boilerplates and
the `press` auth group. It does not alter News or existing content/memberships.
Reversal drops Press content but leaves group membership untouched.

`0002_initial_boilerplates` supplies concise EN/DE/ES company descriptions based
on the existing home/lessons content in `core/cms_seed.json`. It fills only empty
standards (including visually empty HTML), preserves customized text and leaves
all existing release snapshots untouched. Reversal does not remove editable text.

Tests import no application settings/.env and use only the disposable PostgreSQL
cluster at `127.0.0.1:55439`, creating/dropping `test_projectodo_press`. Follow the
existing Guestbook local-cluster setup. Test-only PDF text verification uses pypdf
from `press/requirements-tests.txt`, not a production dependency.

```powershell
backend/.venv/Scripts/python.exe backend/manage.py test press --settings=press.settings_tests --noinput -v 1
backend/.venv/Scripts/python.exe backend/manage.py check --settings=press.settings_tests
backend/.venv/Scripts/python.exe backend/manage.py makemigrations press --settings=press.settings_tests --check --dry-run
npm.cmd run test:press
npx.cmd tsc --noEmit --incremental false
```
