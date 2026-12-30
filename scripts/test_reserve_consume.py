import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import reserve_consume as rc

DRAFT = {"keyword": "car stuck in snow", "status": "verified", "sources": [{"url": "https://www.ready.gov/car"}],
         "raw": '---\nslug: "stuck"\n---\nKeep a kit.\n===EVIDENCE===\n[{"claim":"kit","url":"https://www.ready.gov/car","quote":"Keep an emergency kit in your car."}]'}
PAGES = [{"url": "https://www.ready.gov/car", "text": "Keep an emergency kit in your car."}]


class ConsumeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for folder in ("data/reserve", "posts"):
            (root / folder).mkdir(parents=True)
        (root / "data/publishing.json").write_text('{"provider_policy": "subscription_preferred"}')
        self.item, self.posts = root / "data/reserve/a.cms", root / "posts"
        self.item.write_bytes(b"sealed")
        self.published, self.today, self.fail = True, 0, False
        for name, value in {"ROOT": root, "RESERVE": root / "data/reserve", "SLUG": root / "slug.txt", "POSTS_DIR": self.posts,
                            "published_today": lambda: self.today, "daily_limit": lambda: 1}.items():
            patcher = mock.patch.object(rc, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_command(self, command, check):
        if command[0] == "openssl":
            Path(command[-1]).write_text(json.dumps(DRAFT))
        elif self.fail:
            raise subprocess.CalledProcessError(1, command)
        elif self.published:
            rc.SLUG.write_text("stuck")

    def consume(self, pages=PAGES):
        return rc.consume("key", run=self.run_command, retrieve=lambda _: pages)

    def test_publishes_once_and_removes_the_item(self):
        self.assertTrue(self.consume())
        self.assertFalse(self.item.exists())
        self.assertFalse(self.consume())

    def test_temporary_trouble_keeps_the_item(self):
        self.today = 1
        self.assertFalse(self.consume())
        self.today = 0
        self.assertFalse(self.consume(pages=[]))
        self.fail = True
        self.assertFalse(self.consume())
        self.fail, self.published = False, False
        self.assertFalse(self.consume())
        self.assertTrue(self.item.exists())

    def test_a_claim_no_longer_on_the_page_is_held(self):
        self.assertFalse(self.consume(pages=[{**PAGES[0], "text": "Different words now."}]))
        self.assertTrue(self.item.with_suffix(".held").exists())

    def test_an_article_already_on_the_site_is_not_published_twice(self):
        (self.posts / "stuck.md").write_text("x")
        self.assertFalse(self.consume())
        self.assertFalse(self.item.exists())


if __name__ == "__main__":
    unittest.main()
