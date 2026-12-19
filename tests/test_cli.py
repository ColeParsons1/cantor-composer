import contextlib
import io
import os
import shutil
import tempfile
import unittest

from cantor import cli


def run_cli(argv):
    """Run the CLI in-process; return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:  # argparse errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.mid = os.path.join(self.tmp, "x.mid")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_bad_tempo_is_rejected_before_writing(self):
        for tempo in ("0", "-5", "1", "1000", "fast"):
            code, _, err = run_cli(["--tempo", tempo, "--bars", "2", "--out", self.mid])
            self.assertEqual(code, 2, tempo)
            self.assertIn("argument --tempo", err)
        self.assertFalse(os.path.exists(self.mid))

    def test_bad_bars_are_rejected(self):
        for bars in ("0", "-3", "100000"):
            code, _, err = run_cli(["--bars", bars, "--out", self.mid])
            self.assertEqual(code, 2, bars)
            self.assertIn("argument --bars", err)

    def test_tempo_limits_are_accepted(self):
        for tempo in ("20", "400"):
            code, stdout, _ = run_cli(["--tempo", tempo, "--bars", "2",
                                       "--quiet", "--out", self.mid])
            self.assertEqual(code, 0, tempo)
            self.assertIn("wrote", stdout)

    def test_bad_key_is_a_clean_error(self):
        code, _, err = run_cli(["--key", "H", "--out", self.mid])
        self.assertEqual(code, 2)
        self.assertIn("error: bad key name", err)


if __name__ == "__main__":
    unittest.main()
