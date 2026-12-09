PROJECTODO NEWS + PRESS PRESENTATION PACKAGE
Prepared locally on 8 December 2026. No production import/removal has been run.

CONTENTS
11 selected News articles, 15 News image records, 3 News pin assignments,
8 selected Press releases and 6 Press photograph records.
News ownership is supplied by an EXISTING administrator on the target.
The two corresponding Press service overviews retain their shared language link.
Published-release boilerplate snapshots are included exactly as stored, including
the snapshot for the release that currently omits boilerplate.

No accounts, passwords, sessions, tokens, memberships, permission settings,
general company boilerplate configuration, environment variables, credentials,
database connection strings or other application data are included.

All actual images are EXTERNAL HTTPS URLs. There are no referenced local image
files and no assets to upload/copy on the target. External URLs are left unchanged;
no duplicate downloads are packaged. No PDFs are included: the application
generates them from the imported release and its own stored snapshot on request.
This utility rejects unreviewed private/local file assets rather than attempting
to publish them through the CMS. It is purpose-built for this reviewed package.

COPY AND PRESENTATION
All English News headlines, existing subheadlines and bodies have been replaced
with professional illustrative text. The one article without a subheadline still
has none. Three English image-alt placeholders were also replaced with neutral
sample-photo descriptions. German and Spanish News text/alt fields are UNCHANGED,
including their existing Latin placeholders; English has not been copied into them.
The pictures, numbering, positions, alignments and collapsed selections are intact.
Draft/publication flags, timestamps, date ranges, pin assignments and ordering are
preserved, even where an example is outside its public display window.

On 8 December 2026, 6 News articles are publicly eligible, 3 are drafts, one is
expired (displayed only on 7 December) and one is scheduled from 14 December.
All 8 Press releases are published and eligible for a Press member, with expired
embargoes. Dates have NOT been shifted for the demonstration. Review these examples
in the administration interface where normal publication rules hide them.

IMPORTANT: this tool does NOT restrict News or change any other access permissions.
Apply the intended temporary News restriction yourself before using the live demo.

FILES
data.json: selected content and relationships, with no source user IDs.
manifest.json: exact record/file inventory, image URLs and SHA-256 integrity hashes.
demo_transfer.py: add-only import and exact-receipt removal utility.
VERIFICATION.txt: isolated local verification results and remaining operational notes.
Keep this package intact: data.json is checked against the manifest before any action.

PREPARATION ON THE TARGET (operator only)
1. Deploy/review the application and its normal migrations separately. This utility
   never runs migrations or changes application settings. Target models must match.
2. Take your normal database backup and review the package/manifest.
3. Copy the extracted package to a convenient directory on the target. Examples
   below assume demo-news-press/ beneath the project root (not the public web root).
4. Choose an EXISTING active webmaster or superuser username for News ownership.
   A staff-only account without those application rights is rejected.
5. Choose a writable, private receipt path OUTSIDE the package and keep a durable
   copy. The receipt contains IDs/hashes and image-ID mappings, not account details.

Windows examples below use backend\.venv\Scripts\python.exe. On Linux use the
application's Python executable, for example backend/.venv/bin/python. Run commands
from the Projectodo repository root. Replace YOUR_ADMIN_USERNAME and receipt paths.
The utility loads backend_project.settings; --settings permits an explicit alternate
settings module. Inspect does not load application settings or connect to a DB.

INSPECT (no DB access)
backend\.venv\Scripts\python.exe demo-news-press/demo_transfer.py inspect

PREVIEW IMPORT (no writes)
backend\.venv\Scripts\python.exe demo-news-press/demo_transfer.py import --admin YOUR_ADMIN_USERNAME --receipt C:/private/projectodo-demo-receipt.json

ACTUAL IMPORT (operator's reviewed live action)
backend\.venv\Scripts\python.exe demo-news-press/demo_transfer.py import --admin YOUR_ADMIN_USERNAME --receipt C:/private/projectodo-demo-receipt.json --apply --allow-nonlocal

--apply is required to write. A non-local DB is refused unless --allow-nonlocal is
explicitly supplied. Do not use that flag while testing this package locally.

IMPORT SAFETY AND CONFLICTS
- One transaction creates the entire batch in relationship order. An error rolls
  back all database rows/pins, including if the receipt cannot be written.
- News and Press content IDs and Press photo IDs are preserved. ANY existing matching
  content/photo ID, or an existing Press language-group ID, causes an abort.
- News image numeric IDs are allocated afresh, with source-to-target mapping in the
  receipt. Thus existing image rows cannot be overwritten by local numeric IDs.
- All three migrated News pin slots must exist. Any required slot occupied by ANY
  existing article (even an expired pin) causes an abort. No live pin is displaced.
  If there is a conflict, stop and review; do not clear live pins just to force this
  package through. A reviewed content-only variant would be a separate decision.
- Source timestamps and display dates are restored after insertion, preserving
  ordering. Source users are never looked up or created. News ownership points to
  the target administrator supplied in the command.
- No models for users, groups, general boilerplates or configuration are written.
- Repeating an import is deliberately refused, whether the same receipt is supplied
  or a new receipt path is used. It never silently merges or updates target rows.

DURABLE RECEIPT / EPHEMERAL HOSTING
Do not rely solely on a file inside an ephemeral deployment or one-off dyno.
Add --receipt-stdout to an ACTUAL import command to print the complete receipt as
JSON instead of the short success summary. Capture that stdout on your own machine
or copy the target receipt to durable private storage before the process ends.
Check that the captured file is valid JSON and lists 19 records. Platform banners
must not be mixed into it. UTF-8 with or without a BOM is accepted on removal.

Keep an unchanged copy off-host. To remove later, supply that exact receipt on the
same target installation (copy it into the new one-off environment if necessary).
A receipt is written before DB commit as a recovery record; in a rare commit failure
it can remain with no corresponding rows. Preview removal then reports zero. Never
discard an import receipt just because the hosting filesystem is temporary.

PREVIEW REMOVAL (no changes)
backend\.venv\Scripts\python.exe demo-news-press/demo_transfer.py remove --admin YOUR_ADMIN_USERNAME --receipt C:/private/projectodo-demo-receipt.json --allow-nonlocal

ACTUAL REMOVAL (operator only, after the demonstration)
backend\.venv\Scripts\python.exe demo-news-press/demo_transfer.py remove --admin YOUR_ADMIN_USERNAME --receipt C:/private/projectodo-demo-receipt.json --apply --allow-nonlocal

REMOVAL SAFETY
Removal checks the batch, payload hash, target database fingerprint and exact record
set in the receipt. Each current record and its children/pins must still match its
post-import fingerprint. An edited, re-pinned or replaced sample causes the ENTIRE
removal to stop before deletion. Review that change; the utility has no force mode.
Already-missing records are harmless, and a completed removal can be run again.
The existing application deletion services remove only the imported articles,
releases, children and their pin assignments. Permanent pin-slot rows remain.
General boilerplates, unrelated articles, users and shared external image URLs are
untouched. No external file or source website is deleted or fetched. This package
creates no local/cloud image binaries to clean up.
Keep the final receipt and package until the demonstration's recovery window closes.

RECOVERY
If import fails, investigate the reported conflict/error. Do not edit IDs or hashes
to bypass a collision. Check the receipt and preview removal before retrying. If the
connection failed during commit, use the receipt to determine whether the batch
exists. On success, preserve the receipt. If samples are later edited, manual review
of those exact receipt IDs is required before deleting them.

The local source-copy backup news-before.json is kept outside this distribution in
NoGit/news-press-demo-2026-12-08/. It is NOT a live-site restore fixture and must not
be imported over live records. Normal site backups remain the recovery mechanism for
unrelated production data; this utility never replaces them.
