import io
import json
import logging
from functools import wraps

from botocore.exceptions import BotoCoreError, ClientError

from django.core.exceptions import PermissionDenied, RequestDataTooBig, ValidationError, ImproperlyConfigured
from django.core.files.storage import storages
from django.core.paginator import Paginator
from django.db import IntegrityError, models
from django.http import FileResponse, Http404, JsonResponse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods

from .content import sanitize_html
from .models import Boilerplate, Photograph, PressRelease
from .pdf import release_pdf
from .services import (boilerplate_for, delete_photo, delete_release, require_manager,
                       save_boilerplate, save_photo, save_release, visible_releases)
from .validation import BERLIN, fail


def private(response):
    response["Cache-Control"] = "private, no-store"
    response["Vary"] = "Cookie"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def response(data, status=200):
    return private(JsonResponse(data, status=status))


def endpoint(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except PermissionDenied:
            return response({"error": "forbidden"}, 403)
        except (PressRelease.DoesNotExist, Photograph.DoesNotExist, Http404):
            return response({"error": "not_found"}, 404)
        except ValidationError as error:
            return response({"error": getattr(error, "code", None) or "invalid_request"}, 400)
        except IntegrityError:
            return response({"error": "invalid_release"}, 400)
        except (ValueError, UnicodeDecodeError, RequestDataTooBig):
            return response({"error": "invalid_request"}, 400)
    return wrapped


def body(request):
    if request.content_type != "application/json" or len(request.body) > 1048576:
        raise ValueError
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError
    return data


def serialize(release, user):
    now = timezone.now()
    fields = ("locale", "headline", "subheadline", "dateline", "category", "published", "contact", "include_boilerplate")
    data = {field: getattr(release, field) for field in fields}
    data.update(id=str(release.pk), release_group=str(release.release_group), body=sanitize_html(release.body),
                issue_date=release.issue_date.isoformat(), embargo_at=release.embargo_at.astimezone(BERLIN).isoformat(),
                embargo_active=now < release.embargo_at, server_now=now.isoformat(),
                available_from=release.available_from.isoformat() if release.available_from else None,
                available_until=release.available_until.isoformat() if release.available_until else None,
                boilerplate=boilerplate_for(release), boilerplate_frozen=release.boilerplate_snapshot is not None,
                photographs=[photo_data(photo) for photo in release.photographs.all()],
                equivalents=[{"id": str(pk), "locale": locale} for pk, locale in visible_releases(user).filter(
                    release_group=release.release_group).exclude(pk=release.pk).values_list("pk", "locale")],
                pdf_url=f"/api/press/{release.pk}/pdf/")
    return data


def photo_data(photo):
    base = f"/api/press/{photo.release_id}/photos/{photo.pk}/"
    return {"id": str(photo.pk), "label": photo.label, "external_url": photo.external_url,
            "view_url": photo.external_url or base + "?inline=1", "download_url": photo.external_url or base,
            "original_name": photo.original_name}


@endpoint
@require_GET
@ensure_csrf_cookie
def releases(request):
    queryset = visible_releases(request.user)
    locale = request.GET.get("locale")
    if locale:
        if locale not in {"en", "de", "es"}:
            fail("invalid_locale")
        queryset = queryset.filter(locale=locale)
    categories = list(queryset.exclude(category="").order_by("category").values_list("category", flat=True).distinct())
    query = request.GET.get("q", "").strip()
    if len(query) > 500:
        raise ValueError
    if query:
        queryset = queryset.filter(models.Q(headline__icontains=query) | models.Q(subheadline__icontains=query))
    if request.GET.get("category"):
        queryset = queryset.filter(category=request.GET["category"])
    number = int(request.GET.get("page", "1"))
    paginator = Paginator(queryset.prefetch_related("photographs"), 20)
    if number < 1 or number > paginator.num_pages:
        raise Http404
    page = paginator.page(number)
    return response({"releases": [serialize(item, request.user) for item in page], "page": number,
                     "pages": paginator.num_pages, "count": paginator.count, "categories": categories})


@endpoint
@require_GET
def detail(request, release_id):
    release = visible_releases(request.user).prefetch_related("photographs").get(pk=release_id)
    return response(serialize(release, request.user))


@endpoint
@require_http_methods(["POST"])
def admin_create(request):
    require_manager(request.user)
    return response(serialize(save_release(request.user, body(request)), request.user), 201)


@endpoint
@require_http_methods(["PATCH", "DELETE"])
def admin_detail(request, release_id):
    require_manager(request.user)
    if request.method == "DELETE":
        delete_release(request.user, release_id)
        return response({"ok": True})
    return response(serialize(save_release(request.user, body(request), release_id), request.user))


@endpoint
@require_http_methods(["GET", "PUT"])
@ensure_csrf_cookie
def boilerplates(request):
    require_manager(request.user)
    if request.method == "PUT":
        data = body(request)
        if set(data) != {"locale", "body"}:
            raise ValueError
        save_boilerplate(request.user, data["locale"], data["body"])
    return response({"boilerplates": {item.locale: sanitize_html(item.body) for item in Boilerplate.objects.all()}})


@endpoint
@require_http_methods(["POST", "DELETE"])
def admin_photos(request, release_id, photo_id=None):
    require_manager(request.user)
    if request.method == "DELETE":
        if not photo_id:
            raise Http404
        delete_photo(request.user, release_id, photo_id)
        return response({"ok": True})
    upload = None
    if request.content_type == "multipart/form-data":
        upload = request.FILES.get("image")
        if not upload or set(request.FILES) != {"image"}:
            fail("image_format")
        data = request.POST.dict()
    else:
        data = body(request)
    try:
        photo = save_photo(request.user, release_id, data, upload, photo_id)
    except (ImproperlyConfigured, OSError, BotoCoreError, ClientError):
        logging.getLogger(__name__).exception("Private Press upload failed")
        return response({"error": "file_storage"}, 503)
    return response(photo_data(photo), 200 if photo_id else 201)


@endpoint
@require_GET
def photograph(request, release_id, photo_id):
    release = visible_releases(request.user).get(pk=release_id)
    photo = release.photographs.get(pk=photo_id)
    if not photo.storage_key:
        raise Http404  # External URLs are never fetched/proxied by Projectodo.
    try:
        stream = storages["press_private"].open(photo.storage_key, "rb")
    except FileNotFoundError:
        raise Http404 from None
    except (ImproperlyConfigured, OSError, BotoCoreError, ClientError):
        return response({"error": "file_storage"}, 503)
    return private(FileResponse(stream, content_type=photo.content_type,
                                as_attachment=request.GET.get("inline") != "1", filename=photo.original_name))


@endpoint
@require_GET
def pdf(request, release_id):
    release = visible_releases(request.user).get(pk=release_id)
    filename = f"{release.issue_date}-{slugify(release.headline)[:100] or 'press'}-{release.locale}.pdf"
    return private(FileResponse(io.BytesIO(release_pdf(release, timezone.now())), content_type="application/pdf",
                                as_attachment=True, filename=filename))
