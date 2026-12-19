import os
import random
import shutil
import tempfile
import unittest

from cantor import cli
from cantor.melody import (BEATS_PER_BAR, check_piece, compose, plan_harmony)
from cantor.midi import piece_to_midi
from cantor.report import html_report, text_report


class CompositionTests(unittest.TestCase):
    def test_same_seed_same_piece_and_bytes(self):
        a = compose("G", "major", 16, 3)
        b = compose("G", "major", 16, 3)
        self.assertEqual(a.melody, b.melody)
        self.assertEqual(a.bass, b.bass)
        self.assertEqual(piece_to_midi(a), piece_to_midi(b))

    def test_different_seeds_differ(self):
        self.assertNotEqual(compose("G", "major", 16, 3).melody,
                            compose("G", "major", 16, 4).melody)

    def test_bars_are_full_and_contiguous(self):
        for bars in (1, 3, 8, 13, 16):
            p = compose("C", "major", bars, 2)
            t = 0.0
            for n in p.melody:
                self.assertAlmostEqual(n.start, t)
                t += n.dur
            self.assertAlmostEqual(t, bars * BEATS_PER_BAR)
            self.assertEqual(sum(n.dur for n in p.bass), bars * BEATS_PER_BAR)
            self.assertEqual(check_piece(p), [])

    def test_cadence(self):
        for seed in range(10):
            p = compose("D", "major", 16, seed)
            k = p.key
            self.assertEqual(p.chords[-1], 0)
            self.assertEqual(p.chords[-2], 4)
            self.assertEqual(p.melody[-1].pitch % 12, k.tonic_pc)
            self.assertEqual(p.melody[-1].dur, 4.0)
            self.assertLessEqual(abs(p.melody[-1].pitch - p.melody[-2].pitch), 2)
            self.assertEqual(p.bass[-1].pitch % 12, k.tonic_pc)

    def test_downbeats_are_chord_tones(self):
        p = compose("F", "major", 16, 9)
        for n in p.melody:
            if n.start % BEATS_PER_BAR == 0:
                bar = int(n.start // BEATS_PER_BAR)
                self.assertIn(n.pitch % 12, p.key.chord_pcs(p.chords[bar]))

    def test_harmony_plan_phrase_structure(self):
        chords = plan_harmony(16, random.Random(0))
        self.assertEqual(len(chords), 16)
        self.assertEqual(chords[3], 4)      # half cadence ends phrase 1
        self.assertEqual(chords[7], 0)      # authentic cadence ends phrase 2
        self.assertEqual(chords[-2:], [4, 0])

    def test_every_phrase_keeps_its_cadence_for_any_length(self):
        # Regression: with bars % 4 == 1 the final V overwrote the previous
        # consequent's tonic, e.g. 9 bars gave "IV ii V V | I".
        import random
        from cantor.melody import phrase_ends, plan_harmony
        for bars in range(1, 41):
            for seed in range(10):
                ch = plan_harmony(bars, random.Random(seed))
                self.assertEqual(len(ch), bars)
                for end, kind in phrase_ends(bars):
                    if kind == "antecedent":
                        self.assertEqual(ch[end], 4, (bars, seed, ch))
                    elif end >= 1:
                        self.assertEqual(ch[end - 1:end + 1], [4, 0], (bars, seed, ch))

    def test_phrase_ends(self):
        from cantor.melody import phrase_ends
        self.assertEqual(phrase_ends(8), [(3, "antecedent"), (7, "consequent")])
        self.assertEqual(phrase_ends(9), [(3, "antecedent"), (8, "consequent")])
        self.assertEqual(phrase_ends(6), [(3, "antecedent"), (5, "consequent")])
        self.assertEqual(phrase_ends(1), [(0, "consequent")])

    def test_long_pieces_compose_on_the_first_attempts(self):
        # Regression: a single dead-end bar used to restart the whole piece,
        # so 128-bar minor pieces failed all 500 attempts. Bars now retry
        # and backtrack locally.
        from cantor.melody import check_piece
        for mode, bars in (("minor", 128), ("lydian", 128), ("major", 512)):
            piece = compose("C", mode, bars=bars, seed=0)
            self.assertEqual(piece.bars, bars)
            self.assertLessEqual(piece.attempts, 3, (mode, bars))
            self.assertEqual(check_piece(piece), [], (mode, bars))

    def test_consequent_restates_the_opening_motif(self):
        from cantor.melody import motif_source
        self.assertEqual([b for b in range(16) if motif_source(b, 16) is not None], [4, 12])
        self.assertIsNone(motif_source(4, 5))     # the final bar never restates
        rhythm = exact = total = 0
        for seed in range(12):
            piece = compose("F", "major", bars=16, seed=seed)
            for bar in (4, 12):
                a = [n for n in piece.melody if (bar - 4) * 4 <= n.start < (bar - 3) * 4]
                b = [n for n in piece.melody if bar * 4 <= n.start < (bar + 1) * 4]
                total += 1
                rhythm += [n.dur for n in a] == [n.dur for n in b]
                da = [piece.key.midi_to_degree(n.pitch) for n in a]
                db = [piece.key.midi_to_degree(n.pitch) for n in b]
                exact += ([y - x for x, y in zip(da, da[1:])] ==
                          [y - x for x, y in zip(db, db[1:])])
        self.assertEqual(rhythm, total)          # rhythm always restated
        self.assertGreaterEqual(exact, total // 3)  # intervals, when the rules allow

    def test_melody_at_or_before_handles_rests(self):
        from cantor.melody import melody_at_or_before
        from cantor.theory import Note
        notes = [Note(1.0, 1.0, 60, 90), Note(3.0, 1.0, 64, 90)]
        self.assertEqual(melody_at_or_before(notes, 1.5), 60)
        self.assertEqual(melody_at_or_before(notes, 2.5), 60)   # across a rest
        self.assertEqual(melody_at_or_before(notes, 0.0), 60)   # before the start
        self.assertEqual(melody_at_or_before(notes, 3.0), 64)

    def test_phrase_dynamics_arch(self):
        from collections import defaultdict
        by_bar = defaultdict(list)
        for seed in range(6):
            piece = compose("A", "major", bars=16, seed=seed)
            for n in piece.melody[:-1]:
                if n.start % 4 == 0:  # downbeats only: same metric weight
                    by_bar[int(n.start // 4) % 4].append(n.velocity)
            for n in piece.bass:
                self.assertTrue(1 <= n.velocity <= 127)
        mean = {b: sum(v) / float(len(v)) for b, v in by_bar.items()}
        self.assertEqual(mean[0], 90.0)
        self.assertEqual(mean[2], 106.0)
        self.assertGreater(mean[2], mean[1])
        self.assertGreater(mean[1], mean[3])
        self.assertGreater(mean[3], mean[0])

    def test_first_order_markov_also_works(self):
        p = compose("A", "minor", 16, 5, order=1)
        self.assertEqual(check_piece(p), [])

    def test_reports(self):
        p = compose("G", "major", 8, 3)
        txt = text_report(p)
        self.assertIn("PASS", txt)
        page = html_report(p)
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("<svg", page)
        self.assertIn('id="piece-data"', page)


class CliTests(unittest.TestCase):
    def test_cli_writes_midi_and_report(self):
        tmp = tempfile.mkdtemp()
        try:
            mid = os.path.join(tmp, "p.mid")
            rep = os.path.join(tmp, "p.html")
            rc = cli.main(["--key", "G", "--mode", "major", "--seed", "3",
                           "--bars", "8", "--out", mid, "--report", rep, "--quiet"])
            self.assertEqual(rc, 0)
            with open(mid, "rb") as fh:
                self.assertEqual(fh.read(4), b"MThd")
            self.assertTrue(os.path.getsize(rep) > 1000)
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
