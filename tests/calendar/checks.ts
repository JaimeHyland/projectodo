import assert from "node:assert/strict";
import { test } from "node:test";
import { canViewCalendar } from "../../src/lib/permissions";
import { calendarEvents, calendarMessages, calendarRequest, type CalendarEntry } from "../../src/lib/calendar";

test("navigation requires the server's entitlement rather than a role alone", () => {
  assert.equal(canViewCalendar(null), false);
  const user = { username: "teacher", isSuperuser: false, groups: ["teacher"] };
  assert.equal(canViewCalendar(user), false);
  assert.equal(canViewCalendar({ ...user, canViewCalendar: true }), true);
  assert.equal(canViewCalendar({ ...user, isSuperuser: true, canViewCalendar: false }), false);
});

test("all three locales have complete calendar and navigation labels", () => {
  for (const locale of ["en", "de", "es"]) {
    const labels = calendarMessages(locale);
    assert.deepEqual(Object.keys(labels), Object.keys(calendarMessages("en")));
    assert.ok(Object.values(labels).every(value => value.length > 0));
  }
});

test("calendar events retain server timestamps and cancellation information", () => {
  const entry: CalendarEntry = { id: 1, title: "Guitar", course_id: 2, course_status: "active",
    start: "2030-07-08T10:00:00+02:00", end: "2030-07-08T11:00:00+02:00", cancelled: true,
    teacher: null, location: { id: 1, name: "Studio" }, place: null, my_participation: true };
  const event = calendarEvents([entry], "Cancelled")[0];
  assert.equal(event.start, entry.start);
  assert.equal(event.end, entry.end);
  assert.equal(event.title, "Cancelled: Guitar");
  assert.equal(event.extendedProps.entry, entry);
  assert.equal("participants" in event.extendedProps.entry, false);
});

test("calendar requests send credentials, disable caching and distinguish denied access", async () => {
  const original = global.fetch;
  const controller = new AbortController();
  try {
    global.fetch = async (input, options) => {
      assert.equal(String(input), "/api/courses/calendar/entries/?start=2030-01-01&end=2030-02-01");
      assert.equal(options?.credentials, "include");
      assert.equal(options?.cache, "no-store");
      assert.equal(options?.signal, controller.signal);
      return Response.json({ entries: [] });
    };
    assert.deepEqual(await calendarRequest("entries", new URLSearchParams({ start: "2030-01-01", end: "2030-02-01" }), controller.signal), { entries: [] });
    for (const status of [401, 403, 500]) {
      global.fetch = async () => Response.json({}, { status });
      await assert.rejects(calendarRequest("entries", new URLSearchParams()),
        new RegExp(status === 500 ? "error" : "denied"));
    }
  } finally { global.fetch = original; }
});
