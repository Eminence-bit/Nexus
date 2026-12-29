"""Regression tests for the bounded command rule cache."""

import unittest

from orchestrator.router import CommandRouter, MatchType


class RuleMatchCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_route_hits_keep_cache_bounded(self):
        router = CommandRouter()
        router.add_rule("open ", "launch")
        for i in range(1200):
            result = await router.route(f"open document {i}", {})
            self.assertTrue(result.success)
            self.assertEqual(result.action, "launch")
        self.assertEqual(router.get_routing_stats()["match_cache_size"], 1000)
        self.assertNotIn("open document 0", router._match_cache)
        self.assertIn("open document 1199", router._match_cache)
        self.assertEqual(router.match_rule("open document 0").action, "launch")
        self.assertEqual(router.get_routing_stats()["match_cache_size"], 1000)

    def test_mixed_hits_and_misses_share_cache_limit(self):
        router = CommandRouter()
        router.add_rule("open ", "launch")
        for i in range(750):
            self.assertIsNone(router.match_rule(f"unmatched {i}"))
            self.assertEqual(router.match_rule(f"open {i}").action, "launch")
        self.assertEqual(router.get_routing_stats()["match_cache_size"], 1000)
        self.assertNotIn("unmatched 0", router._match_cache)
        self.assertIn("unmatched 749", router._match_cache)
        self.assertIsNone(router.match_rule("unmatched 749"))

    def test_priority_and_match_quality_still_win(self):
        router = CommandRouter()
        router.add_rule(r"open .+", "generic", priority=10,
                        match_type=MatchType.REGEX)
        router.add_rule("open document", "specific", priority=10)
        router.add_rule("open", "lower", priority=5)
        self.assertEqual(router.match_rule("open document").action, "specific")
        self.assertEqual(router.match_rule("open folder").action, "generic")
        self.assertEqual(router.match_rule("open document").action, "specific")

    def test_rule_changes_invalidate_cached_hits_and_misses(self):
        router = CommandRouter()
        self.assertIsNone(router.match_rule("open file"))
        router.add_rule("open", "launch")
        self.assertEqual(router.match_rule("open file").action, "launch")
        router.add_rule("open file", "preview", priority=10)
        self.assertEqual(router.match_rule("open file").action, "preview")
        self.assertTrue(router.remove_rule("open file", "preview"))
        self.assertEqual(router.match_rule("open file").action, "launch")
        router.clear_rules()
        self.assertIsNone(router.match_rule("open file"))


if __name__ == "__main__":
    unittest.main()
