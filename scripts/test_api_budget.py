import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

import claude_utils
import drafts


def client(model="claude-haiku-5-5"):
    usage = SimpleNamespace(input_tokens=1_000_000, output_tokens=0, model_dump=lambda: {})
    reply = SimpleNamespace(model=model, usage=usage, stop_reason="end_turn")
    made = mock.Mock()
    made.messages.create.return_value = reply
    return made


os.environ["SPEND_GUARD"] = "off"  # these tests spend nothing and have no remote


class Budget(unittest.TestCase):
    def test_every_call_is_recorded_and_refused_at_the_limit(self):
        with TemporaryDirectory() as temp:
            ledger = Path(temp) / "costs.jsonl"
            with mock.patch.object(drafts, "LEDGER", ledger), mock.patch.object(claude_utils, "monthly_cap", lambda: 0.1):
                first = client()
                claude_utils.create_message(first, log=lambda *_: None, purpose="variation", model="claude-haiku-5-5", messages=[])
                self.assertIn('"variation"', ledger.read_text())
                second = client()
                with self.assertRaises(claude_utils.BudgetExceeded):
                    claude_utils.create_message(second, log=lambda *_: None, model="claude-haiku-5-5", messages=[])
                second.messages.create.assert_not_called()

    def test_no_script_calls_the_api_around_the_shared_limit(self):
        allowed = {"claude_utils.py", "auto_heal.py"}
        here = Path(__file__).parent
        bad = [p.name for p in here.glob("*.py") if p.name not in allowed and not p.name.startswith("test_")
               and ("messages.create(" in p.read_text("utf-8") or "api.anthropic.com" in p.read_text("utf-8"))]
        self.assertEqual(bad, [])
        self.assertIn("spend_guard.reserve(", (here / "auto_heal.py").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
