"""Read-only lesson calendar. Visibility always follows saved lesson assignments."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from django.db.models import Max, Q
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from user_accounts.permissions import is_webmaster
from .models import CourseMeeting


BERLIN = ZoneInfo("Europe/Berlin")


def visible_meetings(user):
    meetings = CourseMeeting.objects.all()
    if not user.is_authenticated or not user.is_active:
        return meetings.none()
    if is_webmaster(user):
        return meetings
    return meetings.filter(
        (Q(instructor_id=user.pk) & ~Q(instructor_source="open"))
        | Q(participants=user)
    ).distinct()


def can_view_calendar(user):
    return bool(user.is_authenticated and user.is_active and (
        is_webmaster(user) or visible_meetings(user).exists()
    ))


def denied(user):
    if not user.is_authenticated:
        return JsonResponse({"error": "Authentication required"}, status=401)
    if not can_view_calendar(user):
        return JsonResponse({"error": "Calendar access required"}, status=403)
    return None


def person(user):
    return {"id": user.pk, "name": user.get_full_name() or user.username}


@never_cache
@require_GET
def calendar_access(request):
    error = denied(request.user)
    if error is not None:
        return error
    return JsonResponse({"can_view": True, "is_admin": is_webmaster(request.user)})


@never_cache
@require_GET
def calendar_entries(request):
    error = denied(request.user)
    if error is not None:
        return error
    admin = is_webmaster(request.user)
    filters = {"teacher": "instructor_id", "participant": "participants__pk",
               "course": "course_id", "location": "location_id"}
    if set(request.GET) - {"start", "end", *filters}:
        return JsonResponse({"error": "Unsupported filter"}, status=400)
    if not admin and set(request.GET).intersection(filters):
        return JsonResponse({"error": "Administrator filters only"}, status=403)
    try:
        first = date.fromisoformat(request.GET["start"])
        last = date.fromisoformat(request.GET["end"])
        if not 0 < (last - first).days <= 93:
            raise ValueError
        selected = {}
        for key, field in filters.items():
            if key in request.GET:
                value = request.GET[key]
                if not value.isascii() or not value.isdigit() or not 0 < int(value) <= 2147483647:
                    raise ValueError
                selected[field] = int(value)
    except (KeyError, ValueError, OverflowError):
        return JsonResponse({"error": "Use a valid date range (maximum 93 days) and filter IDs"}, status=400)

    meetings = visible_meetings(request.user).filter(**selected)
    # Include lessons starting earlier but extending into the visible window.
    longest = meetings.aggregate(value=Max("duration_minutes"))["value"] or 0
    lookback = min((first - date.min).days, (longest + 1439) // 1440)
    meetings = meetings.filter(date__gte=first - timedelta(days=lookback), date__lt=last)
    meetings = meetings.select_related("course", "instructor", "location", "place", "default_place")
    meetings = meetings.prefetch_related("participants").order_by("date", "start_time", "pk").distinct()
    first_instant = datetime.combine(first, time.min, BERLIN).astimezone(timezone.utc)
    last_instant = datetime.combine(last, time.min, BERLIN).astimezone(timezone.utc)
    entries = []
    for meeting in meetings:
        start = datetime.combine(meeting.date, meeting.start_time, BERLIN)
        end = (start.astimezone(timezone.utc) + timedelta(minutes=meeting.duration_minutes)).astimezone(BERLIN)
        if start.astimezone(timezone.utc) >= last_instant or end.astimezone(timezone.utc) <= first_instant:
            continue
        roster = list(meeting.participants.all())
        entry = {
            "id": meeting.pk, "title": meeting.course.name,
            "course_id": meeting.course_id, "course_status": meeting.course.status,
            "start": start.isoformat(), "end": end.isoformat(),
            "cancelled": meeting.cancelled,
            "teacher": person(meeting.effective_instructor) if meeting.effective_instructor else None,
            "location": {"id": meeting.location_id, "name": meeting.location.name},
            "place": {"name": meeting.effective_place.name} if meeting.effective_place else None,
            "my_participation": any(user.pk == request.user.pk for user in roster),
        }
        # A teacher who attends another teacher's lesson has student-level privacy there.
        if admin or meeting.effective_instructor_id == request.user.pk:
            entry["participants"] = [person(user) for user in roster]
        entries.append(entry)
    return JsonResponse({"timezone": "Europe/Berlin", "entries": entries})


@never_cache
@require_GET
def calendar_filters(request):
    error = denied(request.user)
    if error is not None:
        return error
    if not is_webmaster(request.user):
        return JsonResponse({"error": "Administrator filters only"}, status=403)
    teachers, participants, courses, locations = {}, {}, {}, {}
    for meeting in visible_meetings(request.user).select_related(
        "course", "instructor", "location",
    ).prefetch_related("participants"):
        if meeting.effective_instructor:
            teachers[meeting.instructor_id] = person(meeting.instructor)
        for user in meeting.participants.all():
            participants[user.pk] = person(user)
        courses[meeting.course_id] = {"id": meeting.course_id, "name": meeting.course.name}
        locations[meeting.location_id] = {"id": meeting.location_id, "name": meeting.location.name}
    return JsonResponse({key: sorted(values.values(), key=lambda row: (row["name"], row["id"]))
                         for key, values in (("teacher", teachers), ("participant", participants),
                                             ("course", courses), ("location", locations))})
