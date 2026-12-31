"""Concurrency and failure tests against a real Git remote made for the test. No network, no money."""
import os
import subprocess
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import spend_guard


def run(*args):
    subprocess.run(args, check=True, capture_output=True)


def take(job):
    root, remote = job
    spend_guard.ROOT = Path(root)
    os.environ["SPEND_REMOTE"] = remote
    try:
        spend_guard.reserve(0.3, 1.0, 0.0, "race", "2027-01")
        return True
    except spend_guard.Refused:
        return False


class Guard(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        base = Path(self.temp.name)
        self.remote = str(base / "remote.git")
        run("git", "init", "-q", "--bare", self.remote)
        self.clones = []
        for i in range(6):
            clone = base / f"runner{i}"
            run("git", "init", "-q", str(clone))
            self.clones.append(str(clone))
        patch = mock.patch.object(spend_guard, "ROOT", Path(self.clones[0]))
        patch.start()
        self.addCleanup(patch.stop)
        env = mock.patch.dict(os.environ, {"SPEND_REMOTE": self.remote})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.temp.cleanup)

    def rows(self):
        return spend_guard._read()[1]

    def test_six_runners_at_once_cannot_pass_the_cap(self):
        with ProcessPoolExecutor(max_workers=6) as pool:
            got = list(pool.map(take, [(c, self.remote) for c in self.clones]))
        self.assertEqual(sum(got), 3)  # 3 x 0.30 fits in 1.00, a fourth does not
        self.assertLessEqual(spend_guard.total(self.rows(), "2027-01"), 1.0)

    def test_settling_frees_the_difference_and_a_crash_keeps_the_worst_case(self):
        first = spend_guard.reserve(0.6, 1.0, 0.0, "a", "2027-01")
        with self.assertRaises(spend_guard.Refused):
            spend_guard.reserve(0.6, 1.0, 0.0, "b", "2027-01")
        spend_guard.settle(first, 0.01)
        spend_guard.reserve(0.6, 1.0, 0.0, "b", "2027-01")  # never settled, as after a crash
        self.assertAlmostEqual(spend_guard.total(self.rows(), "2027-01"), 0.61)

    def test_money_recorded_elsewhere_counts_and_no_remote_means_no_call(self):
        with self.assertRaises(spend_guard.Refused):
            spend_guard.reserve(0.2, 1.0, 0.9, "a", "2027-01")
        os.environ["SPEND_REMOTE"] = "/nowhere"
        with self.assertRaises(spend_guard.Refused):
            spend_guard.reserve(0.01, 1.0, 0.0, "a", "2027-01")

    def test_the_worst_case_covers_a_full_reply(self):
        cost = spend_guard.max_cost({"model": "claude-sonnet-5-5", "max_tokens": 100_000, "messages": []})
        self.assertGreaterEqual(cost, 1.0)
        self.assertGreater(spend_guard.max_cost({"model": "claude-sonnet-5-5", "max_tokens": 10, "tools": [{}]}), 0.5)


if __name__ == "__main__":
    unittest.main()
