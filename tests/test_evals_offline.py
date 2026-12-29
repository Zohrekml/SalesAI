import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from _env import setup_test_env  # noqa: E402

setup_test_env()

sys.path.insert(0, str(ROOT / "evals"))
from run_evals import _parse_judge_json, run_offline_evals  # noqa: E402


class OfflineEvalTest(unittest.TestCase):
    def test_offline_persian_eval_suite_passes(self) -> None:
        report = run_offline_evals()

        self.assertEqual(report["failures"], [])
        self.assertEqual(report["passed"], report["total"])
        self.assertGreaterEqual(report["total"], 30)
        for suite in report["suites"].values():
            self.assertEqual(suite["passed"], suite["total"])

    def test_judge_json_parser_handles_fences_and_bad_output(self) -> None:
        passed, reason = _parse_judge_json('```json\n{"pass": true, "reason": "خوب"}\n```')
        self.assertTrue(passed)
        self.assertEqual(reason, "خوب")

        failed, _ = _parse_judge_json('متن اضافه {"pass": false, "reason": "قیمت اشتباه"} پایان')
        self.assertFalse(failed)

        missing, reason = _parse_judge_json("not json at all")
        self.assertIsNone(missing)
        self.assertIn("no JSON", reason)

        not_bool, reason = _parse_judge_json('{"pass": "yes"}')
        self.assertIsNone(not_bool)
        self.assertIn("boolean", reason)


if __name__ == "__main__":
    unittest.main()
