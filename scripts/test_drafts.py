"""A draft that was paid for survives a truncated reply, a failed build and a failed deploy."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import drafts
import generate_post

MESSAGE = SimpleNamespace(
    model="claude-sonnet-5-5", stop_reason="max_tokens",
    usage=SimpleNamespace(input_tokens=8000, output_tokens=2000, cache_creation_input_tokens=0, cache_read_input_tokens=0),
    content=[SimpleNamespace(type="text", text="---\ntitle: T\n---\nhalf an artic")],
)


class DraftSafetyTest(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        self.keywords = folder / "keywords.txt"
        self.keywords.write_text("# DONE [5] flooded road\n", encoding="utf-8")
        for target, name, value in (
            (drafts, "DRAFTS", folder / "review_queue"), (drafts, "LEDGER", folder / "costs.jsonl"),
            (generate_post, "KEYWORDS_FILE", self.keywords), (generate_post, "ANTHROPIC_API_KEY", "test"),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_truncated_reply_is_saved_before_it_is_rejected(self):
        fake = mock.Mock()
        fake.messages.create.return_value = MESSAGE
        with mock.patch.object(generate_post, "make_client", return_value=fake):
            with self.assertRaises(ValueError):
                generate_post.generate_post("flooded road", [], [])
        saved = json.loads(drafts.draft_path("flooded road").read_text(encoding="utf-8"))
        self.assertIn("half an artic", saved["raw"])
        self.assertAlmostEqual(drafts.month_spend(), 0.036)

    def test_failure_after_writing_holds_the_topic_and_keeps_the_draft(self):
        drafts.save("flooded road", status="published", raw="the article")
        with mock.patch.object(generate_post, "log_slot"):
            generate_post.mark_failed()
        self.assertEqual(self.keywords.read_text(encoding="utf-8"), "# HELD [5] flooded road\n")
        self.assertEqual(json.loads(drafts.draft_path("flooded road").read_text(encoding="utf-8"))["raw"], "the article")

    def test_uncovered_topic_is_held_without_paying_the_writer(self):
        self.keywords.write_text("[9] driving in heavy rain\n", encoding="utf-8")
        page = [{"url": "u", "text": "t", "retrieved": "d"}]
        with mock.patch.object(generate_post.source_first, "retrieve", return_value=page), \
             mock.patch.object(generate_post.source_first, "matching_sources", return_value=page):
            keyword, _, reason = generate_post.pick_keyword([], gate=lambda *_: False)
        self.assertIsNone(keyword)
        self.assertIn("# HELD", self.keywords.read_text(encoding="utf-8"))


class WorkflowOrderTest(unittest.TestCase):
    def test_checks_come_before_spending_and_drafts_are_always_uploaded(self):
        text = (Path(__file__).parent.parent / ".github/workflows/daily-post.yml").read_text(encoding="utf-8")
        job = text[:text.index("syndicate-new-1:\n    runs-on")]
        self.assertLess(job.index("--preflight"), job.index("--type general"))
        upload = job[job.index("Encrypt every draft"):job.index("upload-artifact@v4")]
        self.assertIn("if: always()", upload)


if __name__ == "__main__":
    unittest.main()
