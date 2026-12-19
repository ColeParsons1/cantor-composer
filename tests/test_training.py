import contextlib
import io
import os
import shutil
import tempfile
import unittest

from cantor import cli
from cantor.melody import compose, interval_chain, semitones_to_steps
from cantor.midi import melody_from_midi, midi_bytes, piece_to_midi, read_midi
from cantor.theory import Note


class ReadMidiTests(unittest.TestCase):
    def test_reads_back_written_piece(self):
        piece = compose("D", "minor", 8, 11)
        for fmt in (0, 1):
            division, notes = read_midi(piece_to_midi(piece, midi_format=fmt))
            self.assertEqual(division, 480)
            mel = [(n[2], n[3], n[4]) for n in notes if n[1] == 0]
            self.assertEqual(mel, [(n.pitch, n.start, n.dur) for n in piece.melody])
            self.assertEqual(melody_from_midi(piece_to_midi(piece, midi_format=fmt)),
                             piece.melody_line())

    def test_running_status_and_zero_velocity_note_off(self):
        # Hand-made track: 90 3C 64, (running) 3C 00, (running) 3E 64, 80 3E 40
        track = bytes([0x00, 0x90, 0x3C, 0x64,
                       0x83, 0x60, 0x3C, 0x00,     # delta 480, running status
                       0x00, 0x3E, 0x64,
                       0x83, 0x60, 0x80, 0x3E, 0x40,
                       0x00, 0xFF, 0x2F, 0x00])
        data = (b"MThd" + bytes([0, 0, 0, 6, 0, 0, 0, 1, 0x01, 0xE0]) +
                b"MTrk" + len(track).to_bytes(4, "big") + track)
        _, notes = read_midi(data)
        self.assertEqual([(n[2], n[3], n[4]) for n in notes],
                         [(60, 0.0, 1.0), (62, 1.0, 1.0)])

    def test_top_line_of_chords(self):
        chord = [Note(0.0, 1.0, p, 90) for p in (60, 64, 67)]
        chord += [Note(1.0, 1.0, p, 90) for p in (62, 65, 69)]
        self.assertEqual(melody_from_midi(midi_bytes({0: chord})), [67, 69])

    def test_rejects_non_midi(self):
        with self.assertRaises(ValueError):
            read_midi(b"<?xml version")


class TrainingTests(unittest.TestCase):
    def test_semitones_to_steps(self):
        self.assertEqual(semitones_to_steps([60, 62, 64, 60, 72]), [[1, 1, -2, 7]])
        self.assertEqual(semitones_to_steps([60, 62, 80, 79]), [[1], [-1]])

    def test_training_lines_shift_the_chain(self):
        base = interval_chain(1)
        ups = [list(range(60, 84, 2))] * 20   # long runs of rising whole steps
        trained = interval_chain(1, ups)
        self.assertGreater(trained.distribution([1])[1], base.distribution([1])[1] + 100)

    def test_training_changes_the_piece_but_still_passes(self):
        from cantor.melody import check_piece
        line = [72, 71, 69, 67, 65, 64, 62, 60] * 6
        changed = 0
        for seed in range(5):
            plain = compose("C", "major", 8, seed)
            learned = compose("C", "major", 8, seed, training=[line])
            changed += plain.melody_line() != learned.melody_line()
            self.assertEqual(check_piece(learned), [])
        self.assertGreater(changed, 0)

    def test_cli_train_option(self):
        tmp = tempfile.mkdtemp()
        try:
            src = os.path.join(tmp, "src.mid")
            with open(src, "wb") as fh:
                fh.write(piece_to_midi(compose("G", "major", 8, 1)))
            bad = os.path.join(tmp, "bad.mid")
            with open(bad, "wb") as fh:
                fh.write(b"not midi")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                ok = cli.main(["--train", src, "--bars", "4",
                               "--out", os.path.join(tmp, "o.mid")])
                fail = cli.main(["--train", bad, "--out", os.path.join(tmp, "p.mid")])
            self.assertEqual(ok, 0)
            self.assertIn("trained on %s:" % src, out.getvalue())
            self.assertEqual(fail, 2)
            self.assertIn("cannot read", err.getvalue())
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
