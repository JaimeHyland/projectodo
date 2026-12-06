"""Session/CSRF-protected Guestbook endpoints using the existing domain services."""
import json
from datetime import date
from functools import wraps

from django.core.exceptions import PermissionDenied, ValidationError, RequestDataTooBig
from django.core.paginator import Paginator, EmptyPage
from django.http import JsonResponse, Http404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from user_accounts.permissions import is_webmaster
from .content import MAX_CONTENT_BYTES, display_html
from .models import GuestbookEntry
from .services import submit_greeting, published_greetings, moderate_greeting, pin_greeting, unpin_greeting, BERLIN


# API errors are stable codes; interfaces translate them without exposing exceptions.
RATE_ERRORS = {"submission_limit", "pending_limit"}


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
        except (GuestbookEntry.DoesNotExist, Http404):
            return response({"error": "not_found"}, 404)
        except ValidationError as error:
            code = getattr(error, "code", None) or "invalid_request"
            return response({"error": code}, 429 if code in RATE_ERRORS else 400)
        except (ValueError, UnicodeDecodeError, RequestDataTooBig):
            return response({"error": "invalid_request"}, 400)
    return wrapped


def webmaster(request):
    if not request.user.is_active or not is_webmaster(request.user):
        raise PermissionDenied


def serialize(entry, admin=False):
    slot = getattr(entry, "pin_slot", None)
    active = bool(slot and (slot.expires_on is None or slot.expires_on >= timezone.now().astimezone(BERLIN).date()))
    data = {"id": str(entry.pk), "username": entry.author.username, "text": display_html(entry),
            "created_at": entry.created_at.isoformat(), "is_pinned": active}
    if admin:
        data.update(status=entry.status, pin_slot=slot.number if slot else None,
                    pin_expires_on=slot.expires_on.isoformat() if slot and slot.expires_on else None)
    return data


def listing(request, queryset, admin=False):
    page = int(request.GET.get("page", "1"))
    if page < 1:
        raise ValueError
    paginator = Paginator(queryset.select_related("author", "pin_slot"), 20)
    try:
        result = paginator.page(page)
    except EmptyPage:
        raise Http404
    data = {"entries": [serialize(row, admin) for row in result],
            "page": page, "pages": paginator.num_pages}
    if admin:
        data["pending_count"] = _pending_count()
    return response(data)


def _pending_count():
    return GuestbookEntry.objects.filter(status=GuestbookEntry.Status.PENDING).count()


@endpoint
@require_GET
def admin_pending_count(request):
    webmaster(request)
    return response({"pending_count": _pending_count()})


@endpoint
@require_http_methods(["GET", "POST"])
@ensure_csrf_cookie
def entries(request):
    if request.method == "GET":
        return listing(request, published_greetings())
    if not request.user.is_authenticated or not request.user.is_active:
        raise PermissionDenied
    if request.content_type != "application/json":
        raise ValueError
    # Bound markup/URLs separately from the visible-character limit.
    if int(request.META.get("CONTENT_LENGTH") or 0) > MAX_CONTENT_BYTES or len(request.body) > MAX_CONTENT_BYTES:
        raise ValueError
    data = json.loads(request.body)
    if not isinstance(data, dict) or set(data) != {"text"}:
        raise ValueError
    submit_greeting(request.user, data["text"])
    return response({"ok": True, "status": "PENDING"}, 201)


@endpoint
@require_GET
@ensure_csrf_cookie
def admin_entries(request):
    webmaster(request)
    queryset = GuestbookEntry.objects.all().order_by("-created_at", "-id")
    status = request.GET.get("status", "ALL")
    if status not in ("ALL", "PENDING", "PUBLISHED"):
        raise ValueError
    if status != "ALL":
        queryset = queryset.filter(status=status)
    return listing(request, queryset, admin=True)


@endpoint
@require_POST
def admin_action(request, entry_id):
    webmaster(request)
    if request.content_type != "application/json" or len(request.body) > 2048:
        raise ValueError
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError
    action = data.get("action")
    if action in ("publish", "pending", "unpublish", "delete"):
        moderate_greeting(request.user, entry_id, action)
    elif action == "pin":
        expiry = data.get("expires_on")
        if expiry is not None and not isinstance(expiry, str):
            raise ValueError
        slot = data.get("slot")
        pin_greeting(request.user, entry_id, expires_on=date.fromisoformat(expiry) if expiry else None,
                     slot_number=slot)
    elif action == "unpin":
        unpin_greeting(request.user, entry_id)
    else:
        raise ValueError
    return response({"ok": True, "pending_count": _pending_count()})
