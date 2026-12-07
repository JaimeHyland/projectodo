import json
from functools import wraps

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, RequestDataTooBig, ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import Video
from .services import delete_video, pin_video, require_manager, save_video, today, unpin_video, visible_videos
from .validation import LANGUAGES


def response(data, status=200):
    result = JsonResponse(data, status=status)
    result["Cache-Control"] = "private, no-store"
    result["Vary"] = "Cookie"
    return result


def endpoint(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except PermissionDenied:
            return response({"error": "forbidden"}, 403)
        except (Video.DoesNotExist, Http404):
            return response({"error": "not_found"}, 404)
        except ValidationError as error:
            return response({"error": getattr(error, "code", None) or "invalid_request"}, 400)
        except (ValueError, UnicodeDecodeError, RequestDataTooBig):
            return response({"error": "invalid_request"}, 400)
    return wrapped


def body(request):
    if (request.content_type != "application/json"
            or int(request.META.get("CONTENT_LENGTH") or 0) > 262144 or len(request.body) > 262144):
        raise ValueError
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError
    return data


def iso(value):
    return value.isoformat() if value is not None else None


def serialize(video, admin=False):
    slot = getattr(video, "pin_slot", None)
    data = {
        "id": str(video.pk), "youtube_id": video.youtube_id,
        "title_translations": {lang: video.title_translations[lang] for lang in LANGUAGES
                               if lang in video.title_translations},
        "description_translations": {lang: video.description_translations[lang] for lang in LANGUAGES
                                     if lang in video.description_translations},
        "languages": [lang for lang in LANGUAGES
                      if lang in video.title_translations or lang in video.description_translations],
        "published_at": iso(video.published_at),
        "is_pinned": bool(slot and (slot.expires_on is None or slot.expires_on >= today())),
    }
    if admin:
        data.update(published=video.published, available_from=iso(video.available_from),
                    available_until=iso(video.available_until), created_at=iso(video.created_at),
                    updated_at=iso(video.updated_at), created_by=video.created_by_id,
                    pin_slot=slot.number if slot else None, pin_expires_on=iso(slot.expires_on) if slot else None,
                    visibility_rules=[{"id": rule.pk, "user_id": rule.user_id, "group_id": rule.group_id,
                                       "starts_on": iso(rule.starts_on), "ends_on": iso(rule.ends_on)}
                                      for rule in video.visibility_rules.all()])
    return data


def listing(request, queryset, admin=False):
    page_number = int(request.GET.get("page", "1"))
    if page_number < 1:
        raise ValueError
    queryset = queryset.select_related("pin_slot")
    if admin:
        queryset = queryset.prefetch_related("visibility_rules")
    pages = Paginator(queryset, 20)
    try:
        page = pages.page(page_number)
    except EmptyPage:
        raise Http404
    return response({"videos": [serialize(video, admin) for video in page], "page": page_number,
                     "pages": pages.num_pages, "count": pages.count})


@endpoint
@require_GET
@ensure_csrf_cookie
def videos(request):
    return listing(request, visible_videos(request.user))


@endpoint
@require_GET
def detail(request, video_id):
    return response(serialize(visible_videos(request.user).select_related("pin_slot").get(pk=video_id)))


@endpoint
@require_http_methods(["GET", "POST"])
@ensure_csrf_cookie
def admin_videos(request):
    require_manager(request.user)
    if request.method == "POST":
        video = save_video(request.user, body(request))
        return response(serialize(video, admin=True), 201)
    queryset = Video.objects.order_by("-created_at", "-id")
    status = request.GET.get("status", "all")
    if status not in {"all", "published", "draft"}:
        raise ValueError
    if status != "all":
        queryset = queryset.filter(published=status == "published")
    return listing(request, queryset, admin=True)


@endpoint
@require_http_methods(["GET", "PATCH", "DELETE"])
def admin_detail(request, video_id):
    require_manager(request.user)
    if request.method == "DELETE":
        delete_video(request.user, video_id)
        return response({"ok": True})
    if request.method == "PATCH":
        video = save_video(request.user, body(request), video_id)
    else:
        video = Video.objects.select_related("pin_slot").get(pk=video_id)
    return response(serialize(video, admin=True))


@endpoint
@require_POST
def admin_action(request, video_id):
    require_manager(request.user)
    data = body(request)
    action = data.get("action")
    if not isinstance(action, str):
        raise ValueError
    allowed = {"action", "expires_on", "slot"} if action == "pin" else {"action"}
    if set(data) - allowed:
        raise ValueError
    if action in {"publish", "unpublish"}:
        save_video(request.user, {"published": action == "publish"}, video_id)
    elif action == "pin":
        pin_video(request.user, video_id, expires_on=data.get("expires_on"), slot_number=data.get("slot"))
    elif action == "unpin":
        unpin_video(request.user, video_id)
    else:
        raise ValueError
    return response({"ok": True})


@endpoint
@require_GET
def audience_options(request):
    require_manager(request.user)
    return response({"users": list(get_user_model().objects.order_by("username").values("id", "username")),
                     "groups": list(Group.objects.order_by("name").values("id", "name"))})
