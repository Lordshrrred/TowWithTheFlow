import unittest
from pathlib import Path

POSTS = Path(__file__).parent.parent / "content" / "posts"


class Content(unittest.TestCase):
    def test_no_article_is_swallowed_by_an_unclosed_code_fence(self):
        broken = [p.name for p in POSTS.glob("*.md")
                  if sum(line.lstrip().startswith("```") for line in p.read_text(encoding="utf-8").split("\n")) % 2]
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
