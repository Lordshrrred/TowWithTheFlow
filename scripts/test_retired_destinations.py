"""Historical failures must never re-enable a retired destination."""
import unittest
from unittest.mock import patch
import auto_heal
import syndicate_tools as tools


class RetiredDestinationTests(unittest.TestCase):
    def test_old_devto_failure_never_reaches_diagnosis(self):
        with patch.object(auto_heal, "load_health", return_value={"checks": {"devto": {"status": "unhealthy"}}}), \
             patch.object(auto_heal, "heal_platform") as diagnose:
            self.assertEqual(auto_heal.main(), 0)
            diagnose.assert_not_called()

    def test_verify_only_ignores_retired_tool_pairs(self):
        with patch.object(tools, "load_state", return_value={"pairs": {"estimator::devto": {"status": "success", "url": "https://dev.to/example"}}}), \
             patch.object(tools, "eligible_tools", return_value=[{"slug": "estimator", "canonical_url": "https://towwiththeflow.com/tools/estimator/"}]), \
             patch.object(tools, "verify_backlink") as verify, patch.object(tools, "save_state"), patch.object(tools, "log"):
            tools.run(dry_run=False, max_posts=1, platforms=tools.PLATFORMS, verify_only=True, max_generations=0)
            verify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
