from datetime import date, time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase

from courses.models import Course, CourseMeeting, Location
from courses.services.meeting_generation import generate_course_meetings_for_course


class CalendarTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.teacher = User.objects.create_user(username="teacher")
        self.student = User.objects.create_user(username="student")
        self.other_teacher = User.objects.create_user(username="other-teacher")
        self.other_student = User.objects.create_user(username="private-student", email="private@example.test")
        self.unassigned = User.objects.create_user(username="unassigned")
        self.admin = User.objects.create_user(username="admin", is_superuser=True)
        self.webmaster = User.objects.create_user(username="webmaster")
        self.webmaster.groups.add(Group.objects.get_or_create(name="webmaster")[0])
        self.location = Location.objects.create(name="Studio")
        self.course = self.make_course(self.teacher, "Guitar")
        self.course.participants.set([self.student, self.other_student])
        self.meeting = generate_course_meetings_for_course(self.course)[0]
        self.other_course = self.make_course(self.other_teacher, "Ukulele")
        self.other_course.start_time = time(12)
        self.other_course.save()
        self.other_course.participants.add(self.other_student)
        self.other_meeting = generate_course_meetings_for_course(self.other_course)[0]
        self.query = {"start": "2030-01-01", "end": "2030-02-01"}

    def make_course(self, teacher, name):
        return Course.objects.create(
            name=name, instructor=teacher, location=self.location, course_type="group",
            subject="guitar", term_type="all_year", duration_type="one_off",
            start_date=date(2030, 1, 7), start_time=time(10), duration_minutes=60,
        )

    def entries(self, user, **filters):
        self.client.force_login(user)
        response = self.client.get("/api/courses/calendar/entries/", {**self.query, **filters})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()["entries"]

    def test_anonymous_cannot_access_any_calendar_endpoint(self):
        for endpoint in ("access", "entries", "filters"):
            self.assertEqual(self.client.get(f"/api/courses/calendar/{endpoint}/", self.query).status_code, 401)
        self.assertFalse(self.client.get("/api/auth/status/").json()["can_view_calendar"])

    def test_registered_without_lessons_has_no_access_even_with_role_or_course_membership(self):
        self.unassigned.groups.add(Group.objects.get_or_create(name="student")[0])
        self.course.participants.add(self.unassigned)
        self.client.force_login(self.unassigned)
        for endpoint in ("access", "entries", "filters"):
            self.assertEqual(self.client.get(f"/api/courses/calendar/{endpoint}/", self.query).status_code, 403)
        self.assertFalse(self.client.get("/api/auth/status/").json()["can_view_calendar"])

    def test_teacher_sees_only_assigned_lessons_and_necessary_roster(self):
        rows = self.entries(self.teacher)
        self.assertEqual([row["id"] for row in rows], [self.meeting.pk])
        self.assertEqual({p["id"] for p in rows[0]["participants"]}, {self.student.pk, self.other_student.pk})
        self.assertNotIn("email", str(rows))

    def test_student_cannot_retrieve_other_student_details_or_filters(self):
        rows = self.entries(self.student)
        self.assertEqual([row["id"] for row in rows], [self.meeting.pk])
        self.assertTrue(rows[0]["my_participation"])
        self.assertNotIn("participants", rows[0])
        self.assertNotIn("private-student", str(rows))
        self.assertNotIn("private@example.test", str(rows))
        for key in ("teacher", "participant", "course", "location"):
            self.assertEqual(self.client.get("/api/courses/calendar/entries/", {
                **self.query, key: self.other_student.pk,
            }).status_code, 403)
        self.assertEqual(self.client.get("/api/courses/calendar/filters/").status_code, 403)
        self.assertEqual(self.client.get("/api/auth/users/").status_code, 403)
        self.assertEqual(self.client.get(f"/api/courses/meetings/{self.meeting.pk}/").status_code, 403)

    def test_teacher_attending_another_lesson_has_student_privacy_for_that_lesson(self):
        self.other_meeting.participants.add(self.teacher)
        rows = {row["id"]: row for row in self.entries(self.teacher)}
        self.assertIn("participants", rows[self.meeting.pk])
        self.assertNotIn("participants", rows[self.other_meeting.pk])

    def test_both_administrator_types_access_all_lessons_and_filters(self):
        for user in (self.admin, self.webmaster):
            self.assertEqual(len(self.entries(user)), 2)
            self.assertTrue(self.client.get("/api/auth/status/").json()["can_view_calendar"])
            data = self.client.get("/api/courses/calendar/access/").json()
            self.assertEqual(data, {"can_view": True, "is_admin": True})
            options = self.client.get("/api/courses/calendar/filters/").json()
            self.assertEqual({row["id"] for row in options["participant"]}, {self.student.pk, self.other_student.pk})
            self.assertEqual([row["id"] for row in self.entries(user, teacher=self.other_teacher.pk)], [self.other_meeting.pk])
            self.assertEqual([row["id"] for row in self.entries(user, participant=self.student.pk)], [self.meeting.pk])
            self.assertEqual([row["id"] for row in self.entries(user, course=self.course.pk, location=self.location.pk)], [self.meeting.pk])

    def test_historical_visibility_uses_saved_associations_after_course_changes(self):
        CourseMeeting.objects.filter(pk=self.meeting.pk).update(date=date(2020, 1, 7))
        self.course.instructor = self.other_teacher
        self.course.save()
        self.course.participants.set([self.unassigned])
        self.query = {"start": "2020-01-01", "end": "2020-02-01"}
        self.assertEqual([row["id"] for row in self.entries(self.teacher)], [self.meeting.pk])
        self.assertEqual([row["id"] for row in self.entries(self.student)], [self.meeting.pk])
        self.assertEqual(self.entries(self.other_teacher), [])
        self.client.force_login(self.unassigned)
        self.assertEqual(self.client.get("/api/courses/calendar/access/").status_code, 403)

    def test_future_generation_uses_current_roster_and_teacher_without_rewriting_existing(self):
        self.course.instructor = self.other_teacher
        self.course.start_date = date(2030, 1, 14)
        self.course.save()
        self.course.participants.set([self.unassigned])
        fresh = generate_course_meetings_for_course(self.course)[0]
        self.assertEqual(fresh.instructor_id, self.other_teacher.pk)
        self.assertEqual(list(fresh.participants.all()), [self.unassigned])
        self.meeting.refresh_from_db()
        self.assertEqual(self.meeting.instructor_id, self.teacher.pk)
        self.assertTrue(self.meeting.participants.filter(pk=self.student.pk).exists())
        self.assertEqual([row["id"] for row in self.entries(self.unassigned)], [fresh.pk])
        # Deliberate lesson-level roster/teacher changes affect that lesson only.
        fresh.participants.set([self.student])
        fresh.instructor = self.teacher
        fresh.save()
        self.assertEqual({row["id"] for row in self.entries(self.student)}, {self.meeting.pk, fresh.pk})
        self.assertEqual(list(self.course.participants.all()), [self.unassigned])

    def test_cancelled_lessons_remain_visible_to_their_people(self):
        self.meeting.cancelled = True
        self.meeting.save()
        self.assertTrue(self.entries(self.student)[0]["cancelled"])

    def test_access_does_not_depend_on_entries_in_current_view(self):
        self.query = {"start": "2031-01-01", "end": "2031-02-01"}
        self.assertEqual(self.entries(self.student), [])
        self.assertTrue(self.client.get("/api/auth/status/").json()["can_view_calendar"])

    def test_calendar_uses_berlin_wall_time_in_winter_and_summer(self):
        self.assertEqual(self.entries(self.student)[0]["start"], "2030-01-07T10:00:00+01:00")
        CourseMeeting.objects.filter(pk=self.meeting.pk).update(date=date(2030, 7, 8))
        self.query = {"start": "2030-07-01", "end": "2030-08-01"}
        self.assertEqual(self.entries(self.student)[0]["start"], "2030-07-08T10:00:00+02:00")

    def test_range_includes_overlapping_previous_day_and_excludes_end_boundary(self):
        CourseMeeting.objects.filter(pk=self.meeting.pk).update(date=date(2029, 12, 31), start_time=time(23, 30), duration_minutes=90)
        self.assertEqual([row["id"] for row in self.entries(self.student)], [self.meeting.pk])
        CourseMeeting.objects.filter(pk=self.meeting.pk).update(date=date(2030, 2, 1), start_time=time(0))
        self.assertEqual(self.entries(self.student), [])

    def test_invalid_queries_and_write_methods_are_rejected(self):
        self.client.force_login(self.admin)
        for query in ({}, {"start": "bad", "end": "2030-02-01"},
                      {"start": "2030-01-01", "end": "2031-01-01"},
                      {**self.query, "teacher": "-1"}, {**self.query, "unexpected": "1"}):
            self.assertEqual(self.client.get("/api/courses/calendar/entries/", query).status_code, 400)
        for endpoint in ("access", "entries", "filters"):
            self.assertEqual(self.client.post(f"/api/courses/calendar/{endpoint}/").status_code, 405)
