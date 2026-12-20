"""GA4 window comparisons must follow dimension headers, not positional guesses."""
import unittest
from seo_intelligence import normalize_ga_rows


class GaWindowTests(unittest.TestCase):
    def test_both_api_dimension_orders_and_legacy_caches(self):
        for names, values in (
            (["landingPagePlusQueryString", "dateRange"], ["/battery-guide/", "current"]),
            (["dateRange", "landingPagePlusQueryString"], ["current", "/battery-guide/"]),
            ([], ["/battery-guide/", "current"]),
        ):
            with self.subTest(headers=names):
                result = normalize_ga_rows({
                    "dimensionHeaders": [{"name": name} for name in names],
                    "metrics": ["sessions", "engagedSessions"],
                    "rows": [{"dimensionValues": [{"value": value} for value in values], "metricValues": [{"value": "9"}, {"value": "6"}]}],
                })
                self.assertEqual(result["/battery-guide/"]["current"]["sessions"], 9)
                self.assertNotIn("/current/", result)

    def test_an_unknown_window_is_not_silently_previous(self):
        result = normalize_ga_rows({"metrics": ["sessions"], "rows": [{"dimensionValues": [{"value": "/guide/"}, {"value": "unknown"}], "metricValues": [{"value": "99"}]}]})
        self.assertEqual(result, {})


if __name__ == "__main__":
    unittest.main()
