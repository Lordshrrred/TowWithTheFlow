import unittest

from source_first import matching_sources, parse_review, problems, split_evidence, unsafe_advice

SOURCES = [{"url": "https://www.ready.gov/car", "text": "Keep an emergency kit in your car with jumper cables and a flashlight.", "retrieved": "2026-12-27"}]
QUOTE = {"claim": "Keep a kit", "url": "https://www.ready.gov/car", "quote": "Keep an emergency kit in your car"}


class SourceFirstTest(unittest.TestCase):
    def test_clean_draft_passes(self):
        self.assertEqual(problems("Keep a kit. [Ready.gov](https://www.ready.gov/car)", [QUOTE], SOURCES), [])

    def test_invented_link_figure_experience_and_quote_are_caught(self):
        bad = "I've tested this. It costs $150. See https://www.aaa.com/made-up"
        found = " | ".join(problems(bad, [{**QUOTE, "quote": "words that are not there at all"}], SOURCES))
        for expected in ("not retrieved", "Figure not stated", "personal experience", "Quote is not on"):
            self.assertIn(expected, found)

    def test_unreadable_review_blocks(self):
        self.assertTrue(parse_review("looks fine to me"))
        self.assertEqual(parse_review('{"unsupported": [], "contradictions": []}'), [])

    def test_matching_is_by_whole_word(self):
        self.assertFalse(matching_sources("towing price for a notice"))
        self.assertTrue(matching_sources("car stuck in flood water"))

    def test_evidence_is_split_off(self):
        article, evidence = split_evidence('Body\n===EVIDENCE===\n[{"claim": "a"}]')
        self.assertEqual((article, len(evidence)), ("Body", 1))


class LeavingTheCar(unittest.TestCase):
    def test_get_out_needs_a_condition(self):
        self.assertTrue(unsafe_advice("Get everyone out of the car and wait behind the guardrail."))
        self.assertFalse(unsafe_advice("If you may be struck, get out on the side away from traffic."))


if __name__ == "__main__":
    unittest.main()
