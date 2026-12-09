"""Selective, add-only News/Press demonstration import. No migrations or accounts."""
import argparse
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

PACKAGE = Path(__file__).resolve().parent
NEWS = {"id", "headline_translations", "subheadline_translations", "body_translations", "published", "published_at",
        "available_from", "available_until", "created_at", "updated_at", "images", "pin"}
IMAGES = {"id", "article_id", "number", "url", "alt_translations", "position", "alignment", "collapsed"}
PRESS = {"id", "release_group", "locale", "headline", "subheadline", "issue_date", "dateline", "category", "embargo_at",
         "available_from", "available_until", "published", "body", "contact", "include_boilerplate",
         "boilerplate_snapshot", "created_at", "updated_at", "photographs"}
PHOTOS = {"id", "release_id", "label", "external_url", "storage_key", "original_name", "content_type"}
PINS = {"number", "article_id", "starts_on", "ends_on"}


class TransferError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise TransferError(message)


def digest(value):
    from django.core.serializers.json import DjangoJSONEncoder
    return hashlib.sha256(json.dumps(value, cls=DjangoJSONEncoder, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_package():
    raw = (PACKAGE / "data.json").read_bytes()
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    require(hashlib.sha256(raw).hexdigest() == manifest["data_sha256"], "Package checksum mismatch; do not import modified data.")
    data = json.loads(raw)
    require(set(data) == {"schema_version", "batch_id", "news", "press", "assets"} and data["schema_version"] == 1, "Unsupported package schema.")
    require(data["batch_id"] == manifest["batch_id"], "Package batch does not match manifest.")
    # This reviewed package uses external images exclusively. No filesystem/network work is necessary.
    require(data["assets"] == [], "This utility supports this external-images-only package, not unreviewed local assets.")
    seen = {"news": set(), "press": set(), "photos": set(), "images": set(), "pins": set(), "group_locales": set()}

    def external(value):
        url = urlsplit(value)
        require(url.scheme == "https" and url.hostname and url.hostname not in {"localhost", "127.0.0.1", "::1"}
                and not url.username and not url.password, "Only existing external HTTPS image URLs are supported.")

    def unique(kind, value):
        require(value not in seen[kind], f"Duplicate {kind} identity inside package.")
        seen[kind].add(value)

    for article in data["news"]:
        require(set(article) == NEWS, "Unexpected News fields (ownership/accounts must not be exported).")
        uuid.UUID(article["id"])
        unique("news", article["id"])
        require(type(article["published"]) is bool, "Invalid publication flag.")
        for image in article["images"]:
            require(set(image) == IMAGES and image["article_id"] == article["id"], "Invalid News image relationship.")
            unique("images", image["id"])
            external(image["url"])
        pin = article["pin"]
        if pin:
            require(set(pin) == PINS and pin["article_id"] == article["id"] and pin["number"] in (1, 2, 3), "Invalid pin assignment.")
            unique("pins", pin["number"])
    for release in data["press"]:
        require(set(release) == PRESS, "Unexpected Press fields.")
        uuid.UUID(release["id"])
        uuid.UUID(release["release_group"])
        unique("press", release["id"])
        unique("group_locales", (release["release_group"], release["locale"]))
        require(type(release["published"]) is bool and type(release["include_boilerplate"]) is bool, "Invalid publication/boilerplate flag.")
        require(release["boilerplate_snapshot"] is not None, "Missing preserved Press snapshot; refusing target boilerplate fallback.")
        for photo in release["photographs"]:
            require(set(photo) == PHOTOS and photo["release_id"] == release["id"], "Invalid Press photo relationship.")
            require(not photo["storage_key"] and not photo["original_name"] and not photo["content_type"], "Private image binary missing from package.")
            uuid.UUID(photo["id"])
            unique("photos", photo["id"])
            external(photo["external_url"])
    return data


def target_fingerprint():
    from django.conf import settings
    config = settings.DATABASES["default"]
    return digest({key: config.get(key) for key in ("ENGINE", "HOST", "PORT", "NAME")})


def require_target(allow_nonlocal):
    from django.conf import settings
    config = settings.DATABASES["default"]
    local = config.get("HOST") in {"localhost", "127.0.0.1", "::1"}
    local = local and (settings.DEBUG or str(config.get("NAME", "")).startswith("test_"))
    require(local or allow_nonlocal, "Non-local target refused. Only the operator's reviewed live run should use --allow-nonlocal.")


def administrator(username):
    from django.contrib.auth import get_user_model
    from user_accounts.permissions import is_webmaster
    model = get_user_model()
    user = model.objects.filter(**{model.USERNAME_FIELD: username}).first()
    require(user and user.is_active and is_webmaster(user), "Choose an existing active webmaster or superuser; no accounts will be created.")
    return user


def fingerprint(kind, pk):
    from news.models import NewsArticle, NewsPinSlot
    from press.models import PressRelease
    model = NewsArticle if kind == "news" else PressRelease
    row = model.objects.filter(pk=pk).values().first()
    if row is None:
        return None
    obj = model.objects.get(pk=pk)
    if kind == "news":
        children = list(obj.images.order_by("pk").values())
        pins = list(NewsPinSlot.objects.filter(article_id=pk).order_by("number").values())
    else:
        children = list(obj.photographs.order_by("pk").values())
        pins = []
    return digest({"record": row, "children": children, "pins": pins})


def preflight(data):
    from news.models import NewsArticle, NewsPinSlot
    from press.models import PressRelease, Photograph
    require(not NewsArticle.objects.filter(pk__in=[item["id"] for item in data["news"]]).exists(), "News ID collision or duplicate import; nothing will be overwritten.")
    require(not PressRelease.objects.filter(pk__in=[item["id"] for item in data["press"]]).exists(), "Press ID collision or duplicate import; nothing will be overwritten.")
    require(not PressRelease.objects.filter(release_group__in=[item["release_group"] for item in data["press"]]).exists(), "Press language-group collision; refusing to attach samples to existing content.")
    require(not Photograph.objects.filter(pk__in=[photo["id"] for item in data["press"] for photo in item["photographs"]]).exists(), "Press photograph ID collision.")
    slots = list(NewsPinSlot.objects.select_for_update().order_by("number"))
    require([slot.number for slot in slots] == [1, 2, 3], "Target must already have the three migrated News pin slots.")
    needed = {item["pin"]["number"] for item in data["news"] if item["pin"]}
    require(all(slot.article_id is None for slot in slots if slot.number in needed),
            "A required News pin slot is occupied. No live pin will be displaced, even if expired. Import aborted.")


def save_receipt(path, receipt, exclusive=False):
    raw = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode()
    if exclusive:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    else:
        temporary = path.with_name(path.name + ".tmp")
        with temporary.open("wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)


def import_data(data, user, receipt_path, apply=False, allow_nonlocal=False):
    from django.db import transaction
    from news.models import NewsArticle, NewsImage, NewsPinSlot
    from news.content import sanitize_html as news_html
    from press.models import PressRelease, Photograph
    from press.content import sanitize_html as press_html
    from news.services import require_manager
    require_manager(user)
    require_target(allow_nonlocal)
    receipt_path = Path(receipt_path).resolve()
    require(not receipt_path.exists(), "Receipt already exists; duplicate import refused.")
    require(receipt_path.parent.is_dir(), "Create a private receipt directory first.")
    receipt = {"schema_version": 1, "batch_id": data["batch_id"], "data_hash": digest(data),
               "target_hash": target_fingerprint(), "state": "recorded", "records": [], "image_id_map": []}
    with transaction.atomic():
        preflight(data)
        if not apply:
            return {"preview": True, "news": len(data["news"]), "press": len(data["press"])}
        for source in data["news"]:
            fields = {key: value for key, value in source.items() if key not in {"images", "pin", "created_at", "updated_at"}}
            require(all(news_html(value) == value for value in fields["body_translations"].values()), "Unsafe or noncanonical News HTML; review export.")
            article = NewsArticle(**fields, created_by=user)
            article.full_clean()
            article.save(force_insert=True)
            NewsArticle.objects.filter(pk=article.pk).update(created_at=source["created_at"], updated_at=source["updated_at"])
            for entry in source["images"]:
                image = NewsImage(**{key: value for key, value in entry.items() if key not in {"id", "article_id"}}, article=article)
                image.full_clean()
                image.save(force_insert=True)  # Allocate target numeric IDs; never reuse local image IDs.
                receipt["image_id_map"].append({"source": entry["id"], "target": image.pk})
            if source["pin"]:
                entry = source["pin"]
                slot = NewsPinSlot.objects.get(number=entry["number"])
                slot.article = article
                slot.starts_on, slot.ends_on = entry["starts_on"], entry["ends_on"]
                # Date fields need conversion before cross-table model validation.
                from datetime import date
                slot.starts_on = date.fromisoformat(slot.starts_on) if slot.starts_on else None
                slot.ends_on = date.fromisoformat(slot.ends_on) if slot.ends_on else None
                slot.full_clean()
                slot.save(update_fields=["article", "starts_on", "ends_on"])
        for source in data["press"]:
            fields = {key: value for key, value in source.items() if key not in {"photographs", "created_at", "updated_at"}}
            require(press_html(fields["body"]) == fields["body"] and press_html(fields["boilerplate_snapshot"]) == fields["boilerplate_snapshot"], "Unsafe or noncanonical Press HTML; review export.")
            release = PressRelease(**fields)
            release.full_clean()
            release.save(force_insert=True)
            PressRelease.objects.filter(pk=release.pk).update(created_at=source["created_at"], updated_at=source["updated_at"])
            for entry in source["photographs"]:
                photo = Photograph(**{key: value for key, value in entry.items() if key != "release_id"}, release=release)
                photo.full_clean()
                photo.save(force_insert=True)
        for kind in ("news", "press"):
            receipt["records"].extend({"kind": kind, "id": source["id"], "fingerprint": fingerprint(kind, source["id"])} for source in data[kind])
        # A recovery receipt exists before commit. If commit fails, it can still identify
        # the batch; no titles/dates are ever used to find records for removal.
        save_receipt(receipt_path, receipt, exclusive=True)
    return {"imported": True, "news": len(data["news"]), "press": len(data["press"]), "receipt": str(receipt_path)}


def remove_data(data, user, receipt_path, apply=False, allow_nonlocal=False):
    from django.db import transaction
    from news.models import NewsArticle, NewsPinSlot
    from news.services import delete_article
    from press.models import PressRelease
    from press.services import delete_release
    from news.services import require_manager
    require_manager(user)
    require_target(allow_nonlocal)
    receipt_path = Path(receipt_path).resolve()
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    require(receipt["batch_id"] == data["batch_id"] and receipt["data_hash"] == digest(data), "Receipt does not match this package.")
    require(receipt["target_hash"] == target_fingerprint(), "Receipt belongs to another database; removal refused.")
    expected = {(kind, source["id"]) for kind in ("news", "press") for source in data[kind]}
    require({(entry["kind"], entry["id"]) for entry in receipt["records"]} == expected, "Receipt record set mismatch.")
    count = 0
    with transaction.atomic():
        list(NewsPinSlot.objects.select_for_update().order_by("number"))
        list(NewsArticle.objects.select_for_update().filter(pk__in=[x["id"] for x in data["news"]]).order_by("pk"))
        list(PressRelease.objects.select_for_update().filter(pk__in=[x["id"] for x in data["press"]]).order_by("pk"))
        present = []
        for entry in receipt["records"]:
            current = fingerprint(entry["kind"], entry["id"])
            if current is None:
                continue
            require(current == entry["fingerprint"], "An imported sample or its relationships changed. Removal stopped without deleting anything; review the receipt.")
            present.append(entry)
        count = len(present)
        if apply:
            for entry in present:
                (delete_article if entry["kind"] == "news" else delete_release)(user, entry["id"])
    if apply:
        receipt["state"] = "removed"
        save_receipt(receipt_path, receipt)
    return {"removed" if apply else "would_remove": count, "receipt": str(receipt_path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "import", "remove"))
    parser.add_argument("--settings", default="backend_project.settings")
    parser.add_argument("--admin", help="Existing target administrator's username; never exported from the source")
    parser.add_argument("--receipt", type=Path, help="Target-local receipt path, outside the package")
    parser.add_argument("--apply", action="store_true", help="Actually import/remove; default is a read-only preview")
    parser.add_argument("--allow-nonlocal", action="store_true", help="Only for the operator's explicit live target")
    parser.add_argument("--receipt-stdout", action="store_true", help="After apply, print the receipt JSON so the operator can save it off-host")
    args = parser.parse_args()
    data = read_package()
    if args.action == "inspect":
        print(json.dumps({"batch_id": data["batch_id"], "news": len(data["news"]), "press": len(data["press"]), "assets": data["assets"]}, indent=2))
        return
    require(args.admin and args.receipt, "Specify --admin and --receipt.")
    sys.path.insert(0, str(Path.cwd() / "backend"))
    os.environ["DJANGO_SETTINGS_MODULE"] = args.settings
    import django
    django.setup()
    user = administrator(args.admin)
    result = (import_data if args.action == "import" else remove_data)(data, user, args.receipt, args.apply, args.allow_nonlocal)
    if args.receipt_stdout and args.apply:
        result = json.loads(args.receipt.read_text(encoding="utf-8-sig"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never print DB connection strings, SQL parameters or credential-bearing exceptions.
        print(str(error) if isinstance(error, TransferError) else f"Operation aborted ({type(error).__name__}); database transaction rolled back if applicable.", file=sys.stderr)
        sys.exit(1)
