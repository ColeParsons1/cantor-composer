import unittest

from cantor.melody import check_piece, compose
from cantor.theory import Key, Note
from cantor.voicelead import (DEFAULT_RULES, Rules, check_crossing, check_leap_resolution,
                              check_lines, check_max_leap, check_parallels,
                              check_range, generate_bass, is_parallel_perfect)


def rules_of(violations):
    return sorted(set(v.rule for v in violations))


class RuleCheckerTests(unittest.TestCase):
    def test_clean_lines_pass(self):
        upper = [72, 71, 72, 74, 72]
        lower = [48, 55, 57, 55, 48]
        self.assertEqual(check_lines(upper, lower), [])

    def test_planted_parallel_fifths(self):
        v = check_parallels([67, 69], [60, 62])
        self.assertEqual(rules_of(v), ["parallels"])
        self.assertIn("5ths", v[0].message)

    def test_planted_parallel_octaves_and_compound(self):
        self.assertEqual(len(check_parallels([72, 74], [60, 62])), 1)   # octave
        self.assertEqual(len(check_parallels([79, 81], [48, 50])), 1)   # 12th -> 12th
        self.assertTrue(is_parallel_perfect(72, 48, 74, 50))           # 2 octaves

    def test_not_parallel_when_contrary_or_oblique(self):
        self.assertEqual(check_parallels([67, 67], [60, 60]), [])   # repeated
        self.assertEqual(check_parallels([67, 74], [60, 55]), [])   # contrary fifths
        self.assertEqual(check_parallels([67, 67], [60, 55]), [])   # oblique
        self.assertEqual(check_parallels([67, 69], [60, 65]), [])   # 5th -> 3rd

    def test_planted_hidden_fifths_and_octaves(self):
        from cantor.voicelead import check_hidden, is_hidden_perfect
        # E4/C3 (3rd) -> D5/G3 (5th): both rise, upper leaps a 7th.
        v = check_hidden([64, 74], [48, 55])
        self.assertEqual(rules_of(v), ["hidden"])
        self.assertIn("5th", v[0].message)
        # A4/C3 -> C5/C4... rises into an octave with an upper leap of a 3rd.
        self.assertTrue(is_hidden_perfect(69, 53, 72, 60))
        self.assertEqual(rules_of(check_hidden([69, 72], [53, 60])), ["hidden"])

    def test_hidden_needs_similar_motion_and_upper_leap(self):
        from cantor.voicelead import check_hidden
        self.assertEqual(check_hidden([71, 72], [53, 60]), [])   # upper steps
        self.assertEqual(check_hidden([76, 72], [53, 60]), [])   # contrary
        self.assertEqual(check_hidden([69, 72], [60, 60]), [])   # oblique
        self.assertEqual(check_hidden([67, 74], [60, 67]), [])   # parallel, not hidden
        self.assertEqual(check_hidden([64, 69], [48, 53]), [])   # into a 3rd

    def test_planted_unresolved_leading_tone(self):
        from cantor.voicelead import check_leading_tone
        lt = Key("C", "major").leading_tone_pc            # B
        self.assertEqual(lt, 11)
        v = check_leading_tone([72, 71, 67], lt)          # B4 leaps down to G4
        self.assertEqual([(x.rule, x.index) for x in v], [("leading_tone", 2)])
        self.assertEqual(rules_of(check_leading_tone([71, 74], lt)), ["leading_tone"])
        self.assertEqual(rules_of(check_leading_tone([71, 71], lt)), ["leading_tone"])

    def test_leading_tone_exemptions(self):
        from cantor.voicelead import check_leading_tone
        self.assertEqual(check_leading_tone([71, 72], 11), [])      # resolves
        self.assertEqual(check_leading_tone([72, 71, 69], 11), [])  # descending scale
        self.assertEqual(check_leading_tone([74, 71], 11), [])      # last note
        # Modes with a subtonic (whole step below) have no leading tone.
        for mode in ("aeolian", "dorian", "phrygian", "mixolydian"):
            self.assertIsNone(Key("C", mode).leading_tone_pc, mode)
        self.assertEqual(Key("A", "minor").leading_tone_pc, 8)      # G#

    def test_check_piece_catches_planted_leading_tone(self):
        piece = compose("G", "major", bars=4, seed=2)
        self.assertEqual(check_piece(piece), [])
        # Put an F#5 just before a note and make the next note leap away.
        piece.melody[1] = piece.melody[1]._replace(pitch=78)
        piece.melody[2] = piece.melody[2]._replace(pitch=74)
        self.assertIn("leading_tone", rules_of(check_piece(piece)))

    def test_planted_dissonant_outlines(self):
        from cantor.voicelead import check_outline
        self.assertEqual(rules_of(check_outline([60, 64, 70])), ["outline"])
        self.assertEqual(rules_of(check_outline([60, 65, 71])), ["outline"])
        self.assertEqual(rules_of(check_outline([65, 62, 59])), ["outline"])
        self.assertEqual(rules_of(check_outline([60, 67, 76])), ["outline"])
        self.assertEqual(check_outline([60, 64, 67]), [])      # triad, a 5th
        self.assertEqual(check_outline([60, 67, 72]), [])      # octave
        self.assertEqual(check_outline([60, 64, 62, 66]), [])  # a step between
        self.assertEqual(check_outline([60, 66, 62]), [])      # change of direction
        v = check_outline([67, 60, 64, 70])
        self.assertEqual([x.index for x in v], [3])

    def test_cadences_verified_on_composed_pieces(self):
        from cantor.melody import check_cadences
        for bars in (4, 5, 8, 9, 12):
            piece = compose("F", "major", bars=bars, seed=bars)
            self.assertEqual(check_cadences(piece), [], bars)

    def test_planted_cadence_violations(self):
        from cantor.melody import check_cadences
        piece = compose("C", "major", bars=8, seed=4)
        # 1. Antecedent ending on I instead of V.
        broken = compose("C", "major", bars=8, seed=4)
        broken.chords[3] = 0
        self.assertEqual([(v.rule, v.index) for v in check_cadences(broken)],
                         [("cadence", 3)])
        # 2. Final V inverted: put its third in the bass on the downbeat.
        inv = compose("C", "major", bars=8, seed=4)
        i = [k for k, n in enumerate(inv.bass) if n.start == 6 * 4][0]
        inv.bass[i] = inv.bass[i]._replace(pitch=47)   # B2 under G major
        msgs = [v.message for v in check_cadences(inv)]
        self.assertTrue(any("root position" in m for m in msgs), msgs)
        # 3. Melody not ending on the tonic.
        end = compose("C", "major", bars=8, seed=4)
        end.melody[-1] = end.melody[-1]._replace(pitch=64)
        self.assertIn("melody does not end on the tonic",
                      [v.message for v in check_cadences(end)])
        self.assertEqual(check_cadences(piece), [])

    def test_planted_augmented_second(self):
        from cantor.voicelead import check_augmented_seconds
        k = Key("A", "minor")                    # harmonic: F, G#
        v = check_augmented_seconds([69, 65, 68, 69], k.midi_to_degree)
        self.assertEqual([(x.rule, x.index) for x in v], [("augmented_2nd", 2)])
        self.assertEqual(check_augmented_seconds([69, 68, 69, 71], k.midi_to_degree), [])
        # A minor 3rd that skips a degree is fine (A4 -> C5).
        self.assertEqual(check_augmented_seconds([69, 72], k.midi_to_degree), [])
        # Aeolian has no augmented 2nd at all.
        a = Key("A", "aeolian")
        self.assertEqual(check_augmented_seconds([65, 67, 69], a.midi_to_degree), [])

    def test_minor_pieces_avoid_augmented_seconds(self):
        for seed in range(6):
            piece = compose("D", "minor", bars=8, seed=seed)
            self.assertNotIn("augmented_2nd", rules_of(check_piece(piece)))
            lines = piece.melody_line()
            degs = [piece.key.midi_to_degree(p) for p in lines]
            for i in range(1, len(lines)):
                if abs(degs[i] - degs[i - 1]) == 1:
                    self.assertLessEqual(abs(lines[i] - lines[i - 1]), 2)

    def test_planted_unresolved_leap(self):
        self.assertEqual(rules_of(check_leap_resolution([60, 69, 71])), ["leap_resolution"])
        self.assertEqual(rules_of(check_leap_resolution([60, 69, 69])), ["leap_resolution"])
        self.assertEqual(check_leap_resolution([60, 69, 67]), [])
        self.assertEqual(check_leap_resolution([69, 60, 62]), [])
        self.assertEqual(check_leap_resolution([60, 65, 69]), [])   # a 4th is not a leap here

    def test_planted_range_and_max_leap(self):
        self.assertEqual(rules_of(check_range([59, 60], 60, 84)), ["range"])
        self.assertEqual(rules_of(check_max_leap([60, 76], 9)), ["max_leap"])
        self.assertEqual(check_max_leap([60, 69], 9), [])

    def test_planted_crossing(self):
        self.assertEqual(rules_of(check_crossing([60, 62], [55, 64])), ["crossing"])

    def test_planted_crossing_between_bass_onsets(self):
        from cantor.voicelead import check_sustained_crossing
        bass = [Note(0.0, 2.0, 55, 80), Note(2.0, 2.0, 50, 80)]
        mel = [Note(0.0, 1.0, 64, 90), Note(1.0, 1.0, 53, 90),   # F3 under held G3
               Note(2.0, 2.0, 62, 90)]
        v = check_sustained_crossing(mel, bass)
        self.assertEqual([(x.rule, x.index) for x in v], [("crossing", 1)])
        self.assertIn("beat 1", v[0].message)
        mel[1] = Note(1.0, 1.0, 57, 90)
        self.assertEqual(check_sustained_crossing(mel, bass), [])

    def test_check_piece_catches_crossing_between_onsets(self):
        piece = compose("C", "major", bars=4, seed=1)
        self.assertEqual(check_piece(piece), [])
        # Drop an off-beat melody note below the bass held under it.
        for i, n in enumerate(piece.melody):
            if n.start % 2:
                held = [b for b in piece.bass if b.start < n.start < b.start + b.dur][0]
                piece.melody[i] = n._replace(pitch=held.pitch - 1)
                break
        self.assertIn("crossing", rules_of(check_piece(piece)))

    def test_check_lines_reports_every_planted_rule(self):
        upper = [67, 69, 85, 70]   # P5->P5 parallel, leap to 85 (range + max leap)
        lower = [60, 62, 50, 72]   # crossing at the end
        found = rules_of(check_lines(upper, lower))
        for rule in ("parallels", "range", "max_leap", "leap_resolution", "crossing"):
            self.assertIn(rule, found)

    def test_custom_rules(self):
        strict = Rules(upper_max_leap=2)
        self.assertEqual(rules_of(check_lines([60, 64], [48, 48], strict)), ["max_leap"])


class BassGeneratorTests(unittest.TestCase):
    def test_bass_uses_chord_tones_and_obeys_rules(self):
        key = Key("C", "major")
        melody = [72, 72, 71, 72]
        chords = [0, 3, 4, 0]
        onsets = [(c, m, True) for c, m in zip(chords, melody)]
        bass = generate_bass(key, onsets)
        self.assertEqual(len(bass), 4)
        for p, c in zip(bass, chords):
            self.assertIn(p % 12, key.chord_pcs(c))
        self.assertEqual(bass[-1] % 12, 0)  # ends on the root
        self.assertEqual(check_lines(melody, bass), [])

    def test_impossible_constraints_return_none(self):
        key = Key("C", "major")
        # Melody below the whole bass range makes every candidate cross.
        self.assertIsNone(generate_bass(key, [(0, 30, True)]))


class SeededPiecesPass(unittest.TestCase):
    def test_seeded_pieces_have_no_violations(self):
        for key, mode in (("G", "major"), ("C", "major"), ("D", "minor"),
                          ("E", "dorian"), ("Bb", "mixolydian"), ("F#", "aeolian")):
            for seed in range(8):
                piece = compose(key, mode, 16, seed)
                self.assertEqual(check_piece(piece), [], (key, mode, seed))

    def test_planted_violation_in_a_real_piece_is_caught(self):
        piece = compose("G", "major", 8, 3)
        # Move the bass so the first two onsets form parallel octaves.
        u0, u1 = piece.upper_at_bass_onsets()[:2]
        lowered = list(piece.bass)
        lowered[0] = lowered[0]._replace(pitch=u0 - 24)
        lowered[1] = lowered[1]._replace(pitch=u1 - 24)
        if (u1 - u0) == 0:
            self.skipTest("melody repeats; no motion to make parallel")
        piece.bass = lowered
        self.assertIn("parallels", rules_of(check_piece(piece)))
        # And an unresolved leap planted in the melody.
        piece2 = compose("G", "major", 8, 3)
        m = list(piece2.melody)
        m[1] = m[1]._replace(pitch=m[0].pitch + 8)
        m[2] = m[2]._replace(pitch=m[1].pitch + 1)
        piece2.melody = m
        self.assertIn("leap_resolution", rules_of(check_piece(piece2)))


if __name__ == "__main__":
    unittest.main()
