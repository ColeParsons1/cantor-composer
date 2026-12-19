import contextlib
import io
import unittest

from cantor.sweep import ALL_KEYS, format_report, main, parse_range, sweep
from cantor.theory import MODES


class SweepTests(unittest.TestCase):
    def test_parse_range(self):
        self.assertEqual(parse_range("0-4"), [0, 1, 2, 3, 4])
        self.assertEqual(parse_range("1,3,7"), [1, 3, 7])
        self.assertEqual(parse_range("2-3,9"), [2, 3, 9])
        for bad in ("", "5-2", "x"):
            with self.assertRaises(ValueError, msg=bad):
                parse_range(bad)

    def test_every_key_and_mode_passes_including_odd_lengths(self):
        # 15 keys x 7 modes x 3 lengths, one seed: every piece must pass.
        res = sweep(ALL_KEYS, sorted(MODES), [7], [4, 5, 9])
        self.assertEqual(res.pieces, 15 * 7 * 3)
        self.assertEqual(res.failures, [])
        self.assertEqual(dict(res.rule_counts), {})
        report = format_report(res, ALL_KEYS, sorted(MODES), [7], [4, 5, 9])
        self.assertIn("passed 315 / 315 (100.0%)", report)

    def test_failures_are_reported(self):
        res = sweep(["H"], ["major"], [0], [4])   # bad key -> compose error
        self.assertEqual(res.passed, 0)
        self.assertIn("bad key name", res.failures[0][4])

    def test_cli_exit_codes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--keys", "C,G", "--modes", "major,dorian",
                                   "--seeds", "0-1", "--bars", "4"]), 0)
            self.assertEqual(main(["--keys", "H", "--modes", "major",
                                   "--seeds", "0", "--bars", "4"]), 1)
        self.assertIn("swept 8 pieces", out.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["--modes", "klingon"]), 2)
            self.assertEqual(main(["--bars", "0"]), 2)


if __name__ == "__main__":
    unittest.main()
