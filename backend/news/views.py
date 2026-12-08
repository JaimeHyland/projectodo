import json
import logging
from functools import wraps

from django.core.exceptions import PermissionDenied, RequestDataTooBig, ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.core.files.storage import storages
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from core.images import ImageUploadError, prepare_image

from .content import body_sections, sanitize_html
from .models import NewsArticle
from .services import delete_article, public_articles, require_manager, save_article, today


def response(data, status=200):
    result = JsonResponse(data, status=status)
    result["Cache-Control"] = "private, no-store"
    result["Vary"] = "Cookie"
    return result


def admin_response(data, status=200):
    return response({**data, "unpublished_count": NewsArticle.objects.filter(published=False).count()}, status)


def endpoint(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except PermissionDenied:
            return response({"error": "forbidden"}, 403)
        except (NewsArticle.DoesNotExist, Http404):
            return response({"error": "not_found"}, 404)
        except ValidationError as error:
            return response({"error": getattr(error, "code", None) or "invalid_request"}, 400)
        except (ValueError, UnicodeDecodeError, RequestDataTooBig):
            return response({"error": "invalid_request"}, 400)
    return wrapped


def body(request):
    if (request.content_type != "application/json" or int(request.META.get("CONTENT_LENGTH") or 0) > 1048576
            or len(request.body) > 1048576):
        raise ValueError
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError
    return data


def iso(value):
    return value.isoformat() if value is not None else None


def serialize(article, admin=False):
    slot = getattr(article, "pin_slot", None)
    day = today()
    clean_bodies = {language: sanitize_html(text) for language, text in article.body_translations.items()}
    data = {
        "id": str(article.pk), "headline_translations": article.headline_translations,
        "subheadline_translations": article.subheadline_translations,
        "body_translations": clean_bodies,
        "body_sections": {language: body_sections(text) for language, text in clean_bodies.items()},
        "created_at": iso(article.created_at), "published_at": iso(article.published_at),
        "is_pinned": bool(slot and (slot.starts_on is None or slot.starts_on <= day)
                          and (slot.ends_on is None or slot.ends_on >= day)),
        "images": [{"id": image.pk, "url": image.url, "alt_translations": image.alt_translations,
                    "position": image.position, "alignment": image.alignment, "collapsed": image.collapsed}
                   for image in article.images.all()],
    }
    if admin:
        data.update(published=article.published, available_from=iso(article.available_from),
                    available_until=iso(article.available_until), updated_at=iso(article.updated_at),
                    created_by=article.created_by_id, pin_slot=slot.number if slot else None,
                    pin_starts_on=iso(slot.starts_on) if slot else None, pin_ends_on=iso(slot.ends_on) if slot else None)
    return data


def listing(request, queryset, admin=False):
    number = int(request.GET.get("page", "1"))
    if number < 1:
        raise ValueError
    pages = Paginator(queryset.select_related("pin_slot").prefetch_related("images"), 20)
    try:
        page = pages.page(number)
    except EmptyPage:
        raise Http404
    return (admin_response if admin else response)({"articles": [serialize(article, admin) for article in page], "page": number,
                     "pages": pages.num_pages, "count": pages.count})


@endpoint
@require_GET
@ensure_csrf_cookie
def articles(request):
    return listing(request, public_articles())


@endpoint
@require_GET
def detail(request, article_id):
    return response(serialize(public_articles().select_related("pin_slot").prefetch_related("images").get(pk=article_id)))


@endpoint
@require_http_methods(["GET", "POST"])
@ensure_csrf_cookie
def admin_articles(request):
    require_manager(request.user)
    if request.method == "POST":
        return admin_response(serialize(save_article(request.user, body(request)), True), 201)
    queryset = NewsArticle.objects.order_by("-created_at", "-id")
    status = request.GET.get("status", "all")
    if status not in {"all", "draft", "published"}:
        raise ValueError
    if status != "all":
        queryset = queryset.filter(published=status == "published")
    return listing(request, queryset, True)


@endpoint
@require_GET
def admin_unpublished_count(request):
    require_manager(request.user)
    return admin_response({})


@endpoint
@require_POST
def upload_image(request):
    require_manager(request.user)
    try:
        content = prepare_image(request.FILES.get("image"))
    except ImageUploadError as error:
        return response({"error": str(error)}, 400)
    name = None
    try:
        storage = storages["cms"]
        name = storage.save(f"news/{content.name}", content)
        url = request.build_absolute_uri(storage.url(name))
    except Exception:
        logging.getLogger(__name__).exception("News image upload failed")
        if name:
            try:
                storage.delete(name)
            except Exception:
                logging.getLogger(__name__).exception("Unused News image cleanup failed")
        return response({"error": "image_storage"}, 503)
    return response({"url": url})


@endpoint
@require_http_methods(["GET", "PATCH", "DELETE"])
def admin_detail(request, article_id):
    require_manager(request.user)
    if request.method == "DELETE":
        delete_article(request.user, article_id)
        return admin_response({"ok": True})
    article = (save_article(request.user, body(request), article_id) if request.method == "PATCH"
               else NewsArticle.objects.select_related("pin_slot").prefetch_related("images").get(pk=article_id))
    return admin_response(serialize(article, True))


@endpoint
@require_POST
def admin_action(request, article_id):
    require_manager(request.user)
    data = body(request)
    action = data.get("action")
    if not isinstance(action, str):
        raise ValueError
    if action in {"publish", "unpublish", "unpin"} and set(data) == {"action"}:
        values = {"pin": {"enabled": False}} if action == "unpin" else {"published": action == "publish"}
        save_article(request.user, values, article_id)
    elif action == "pin" and not set(data) - {"action", "slot", "starts_on", "ends_on"}:
        save_article(request.user, {"pin": {"enabled": True, **{key: value for key, value in data.items() if key != "action"}}}, article_id)
    else:
        raise ValueError
    return admin_response({"ok": True})
