"""Holiday cache tests: isolated memory cache, no database or network access."""

from datetime import date
from unittest.mock import call, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from courses.services.berlin_holidays import (
    HolidayCalendarUnavailable,
    HolidayPeriod,
    get_berlin_holiday_calendar,
)


@override_settings(CACHES={"default": {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "berlin-holiday-cache-tests",
}})
class BerlinHolidayCacheTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.first = date(2026, 1, 1)
        self.last = date(2026, 12, 31)
        self.key = "berlin-holidays:2026:v1"
        self.old = {"public": [], "school": []}
        self.fresh = {
            "public": [HolidayPeriod(self.first, self.first, "New Year", "public")],
            "school": [HolidayPeriod(
                date(2026, 5, 15), date(2026, 5, 15), "Day off", "school",
            )],
        }

    def load(self, **options):
        return get_berlin_holiday_calendar(self.first, self.last, **options)

    def test_ordinary_cache_hit_avoids_fetch_and_does_not_extend_expiry(self):
        cache.set(self.key, self.old)
        with patch("courses.services.berlin_holidays._fetch_holidays") as fetch, patch(
            "courses.services.berlin_holidays.cache.set",
        ) as cache_set:
            self.assertEqual(self.load(), self.old)
        fetch.assert_not_called()
        cache_set.assert_not_called()

    def test_ordinary_miss_fetches_both_datasets_and_caches_for_24_hours(self):
        with patch("courses.services.berlin_holidays._fetch_holidays", side_effect=[
            self.fresh["public"], self.fresh["school"],
        ]) as fetch, patch(
            "courses.services.berlin_holidays.cache.set", wraps=cache.set,
        ) as cache_set:
            self.assertEqual(self.load(), self.fresh)
        self.assertEqual(fetch.call_args_list, [
            call("PublicHolidays", self.first, self.last, "public"),
            call("SchoolHolidays", self.first, self.last, "school"),
        ])
        cache_set.assert_called_once_with(self.key, self.fresh, timeout=86400)
        self.assertEqual(cache.get(self.key), self.fresh)

    def test_refresh_bypasses_reads_and_replaces_cached_result(self):
        cache.set(self.key, self.old)
        with patch("courses.services.berlin_holidays.cache.get") as cache_get, patch(
            "courses.services.berlin_holidays._fetch_holidays",
            side_effect=[self.fresh["public"], self.fresh["school"]],
        ) as fetch, patch(
            "courses.services.berlin_holidays.cache.set", wraps=cache.set,
        ) as cache_set:
            self.assertEqual(self.load(force_refresh=True), self.fresh)
        cache_get.assert_not_called()
        self.assertEqual(fetch.call_count, 2)
        cache_set.assert_called_once_with(self.key, self.fresh, timeout=86400)
        self.assertEqual(cache.get(self.key), self.fresh)

    def test_refresh_failure_in_either_dataset_preserves_previous_cache(self):
        for fail_on in ("public", "school"):
            with self.subTest(fail_on=fail_on):
                cache.set(self.key, self.old)
                error = HolidayCalendarUnavailable("Unavailable")
                responses = [error] if fail_on == "public" else [self.fresh["public"], error]
                with patch(
                    "courses.services.berlin_holidays._fetch_holidays", side_effect=responses,
                ), patch("courses.services.berlin_holidays.cache.set") as cache_set:
                    with self.assertRaises(HolidayCalendarUnavailable) as caught:
                        self.load(force_refresh=True)
                self.assertIs(caught.exception, error)
                cache_set.assert_not_called()
                self.assertEqual(cache.get(self.key), self.old)

    def test_refresh_failure_without_previous_cache_does_not_cache_partial_data(self):
        with patch("courses.services.berlin_holidays._fetch_holidays", side_effect=[
            self.fresh["public"], HolidayCalendarUnavailable("Unavailable"),
        ]):
            with self.assertRaises(HolidayCalendarUnavailable):
                self.load(force_refresh=True)
        self.assertIsNone(cache.get(self.key))

    def test_disabling_writes_still_reads_cached_data(self):
        cache.set(self.key, self.old)
        with patch("courses.services.berlin_holidays._fetch_holidays") as fetch, patch(
            "courses.services.berlin_holidays.cache.set",
        ) as cache_set:
            self.assertEqual(self.load(cache_results=False), self.old)
        fetch.assert_not_called()
        cache_set.assert_not_called()

    def test_disabling_writes_fetches_cache_miss_without_populating_cache(self):
        with patch("courses.services.berlin_holidays._fetch_holidays", side_effect=[
            self.fresh["public"], self.fresh["school"],
        ]) as fetch, patch("courses.services.berlin_holidays.cache.set") as cache_set:
            self.assertEqual(self.load(cache_results=False), self.fresh)
        self.assertEqual(fetch.call_count, 2)
        cache_set.assert_not_called()
        self.assertIsNone(cache.get(self.key))

    def test_refresh_with_writes_disabled_is_rejected_before_io(self):
        with patch("courses.services.berlin_holidays.cache.get") as cache_get, patch(
            "courses.services.berlin_holidays._fetch_holidays",
        ) as fetch, patch("courses.services.berlin_holidays.cache.set") as cache_set:
            with self.assertRaisesMessage(ValueError, "requires cache_results=True"):
                self.load(force_refresh=True, cache_results=False)
        cache_get.assert_not_called()
        fetch.assert_not_called()
        cache_set.assert_not_called()

    def test_refresh_updates_each_requested_year_and_filters_returned_periods(self):
        next_key = "berlin-holidays:2027:v1"
        cache.set(self.key, self.old)
        cache.set(next_key, self.old)
        next_year = {
            "public": [HolidayPeriod(date(2027, 1, 1), date(2027, 1, 1), "New Year", "public")],
            "school": [],
        }
        with patch("courses.services.berlin_holidays._fetch_holidays", side_effect=[
            self.fresh["public"], self.fresh["school"],
            next_year["public"], next_year["school"],
        ]) as fetch:
            result = get_berlin_holiday_calendar(
                date(2026, 12, 1), date(2027, 1, 31), force_refresh=True,
            )
        self.assertEqual(fetch.call_args_list, [
            call("PublicHolidays", self.first, self.last, "public"),
            call("SchoolHolidays", self.first, self.last, "school"),
            call("PublicHolidays", date(2027, 1, 1), date(2027, 12, 31), "public"),
            call("SchoolHolidays", date(2027, 1, 1), date(2027, 12, 31), "school"),
        ])
        self.assertEqual(result, next_year)
        self.assertEqual(cache.get(self.key), self.fresh)
        self.assertEqual(cache.get(next_key), next_year)
