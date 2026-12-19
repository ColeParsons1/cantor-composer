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



class CheckCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, name, data):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_composed_piece_passes(self):
        from cantor.melody import compose
        from cantor.midi import piece_to_midi
        for fmt in (0, 1):
            path = self.write("ok%d.mid" % fmt, piece_to_midi(
                compose("E", "minor", 8, 3), midi_format=fmt))
            code, out, _ = run_cli(["--check", path, "--key", "E", "--mode", "minor"])
            self.assertEqual(code, 0, fmt)
            self.assertIn("voice leading: PASS", out)

    def test_planted_parallels_and_rests_are_handled(self):
        from cantor.midi import midi_bytes
        from cantor.theory import Note
        # Melody rests on beat 2 (no note sounding at the bass onset there).
        mel = [Note(0, 1, 67, 90), Note(1, 0.5, 69, 90), Note(2.5, 0.5, 71, 90),
               Note(3, 1, 72, 90)]
        bass = [Note(0, 1, 60, 80), Note(1, 1, 62, 80), Note(2, 1, 55, 80),
                Note(3, 1, 48, 80)]
        path = self.write("bad.mid", midi_bytes({0: mel, 1: bass}))
        code, out, _ = run_cli(["--check", path, "--key", "C"])
        self.assertEqual(code, 1)
        self.assertIn("[parallels] parallel 5ths into onset 1", out)

    def test_unreadable_or_single_voice_files(self):
        from cantor.midi import midi_bytes
        from cantor.theory import Note
        code, _, err = run_cli(["--check", self.write("x.mid", b"nope")])
        self.assertEqual(code, 2)
        self.assertIn("cannot check", err)
        one = self.write("one.mid", midi_bytes({0: [Note(0, 1, 60, 90)]}))
        code, _, err = run_cli(["--check", one])
        self.assertEqual(code, 2)
        self.assertIn("needs two voices", err)


if __name__ == "__main__":
    unittest.main()
