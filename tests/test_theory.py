import unittest

from cantor.theory import Key, midi_to_name, parse_pitch_class


class TheoryTests(unittest.TestCase):
    def test_pitch_class_parsing(self):
        self.assertEqual(parse_pitch_class("G"), 7)
        self.assertEqual(parse_pitch_class("F#"), 6)
        self.assertEqual(parse_pitch_class("Bb"), 10)
        self.assertEqual(parse_pitch_class("Cb"), 11)
        with self.assertRaises(ValueError):
            parse_pitch_class("H")

    def test_degree_mapping_round_trip(self):
        k = Key("G", "major")
        self.assertEqual(k.degree_to_midi(0), 67)
        self.assertEqual(k.degree_to_midi(-1), 66)   # F#4 leading tone
        self.assertEqual(k.degree_to_midi(7), 79)
        for d in range(-10, 15):
            self.assertEqual(k.midi_to_degree(k.degree_to_midi(d)), d)
        self.assertIsNone(k.midi_to_degree(68))      # G#: not in G major

    def test_diatonic_triads(self):
        k = Key("C", "major")
        self.assertEqual([k.roman(r) for r in range(7)],
                         ["I", "ii", "iii", "IV", "V", "vi", "vii\u00b0"])
        self.assertEqual(k.chord_pcs(4), [7, 11, 2])
        m = Key("A", "minor")  # harmonic minor: major V with G#
        self.assertEqual(m.roman(4), "V")
        self.assertIn(8, m.chord_pcs(4))
        self.assertEqual(Key("A", "aeolian").roman(4), "v")

    def test_key_signatures(self):
        self.assertEqual(Key("G").key_signature(), (1, 0))
        self.assertEqual(Key("F").key_signature(), (-1, 0))
        self.assertEqual(Key("E", "minor").key_signature(), (1, 1))
        self.assertEqual(Key("D", "dorian").key_signature(), (0, 1))
        self.assertEqual(Key("Eb", "major").key_signature(), (-3, 0))

    def test_key_signature_follows_tonic_spelling(self):
        # Enharmonic pairs must not share a signature.
        self.assertEqual(Key("Gb").key_signature(), (-6, 0))
        self.assertEqual(Key("F#").key_signature(), (6, 0))
        self.assertEqual(Key("C#").key_signature(), (7, 0))
        self.assertEqual(Key("Db").key_signature(), (-5, 0))
        self.assertEqual(Key("Cb").key_signature(), (-7, 0))
        self.assertEqual(Key("A#", "minor").key_signature(), (7, 1))
        self.assertEqual(Key("Bb", "minor").key_signature(), (-5, 1))
        self.assertEqual(Key("D#", "aeolian").key_signature(), (6, 1))
        self.assertEqual(Key("Eb", "dorian").key_signature(), (-5, 1))   # = Db major
        self.assertEqual(Key("F#", "lydian").key_signature(), (7, 0))
        self.assertEqual(Key("Ab", "mixolydian").key_signature(), (-5, 0))
        # Theoretical keys fall back to the enharmonic signature.
        self.assertEqual(Key("G#").key_signature(), (-4, 0))   # = Ab major
        self.assertTrue(Key("Gb").uses_flats)
        self.assertFalse(Key("C#").uses_flats)

    def test_signature_matches_spelled_scale(self):
        # For every non-theoretical key, the signature equals the number of
        # sharps minus flats in the scale as spelled (natural-minor based).
        sharps = lambda name: name.count("#") - name.count("b", 1)
        for tonic in ("C", "G", "D", "A", "E", "B", "F#", "C#", "F", "Bb",
                      "Eb", "Ab", "Db", "Gb", "Cb"):
            for mode in ("major", "aeolian", "dorian", "phrygian", "lydian",
                         "mixolydian"):
                k = Key(tonic, mode)
                spelled = [k.spell(k.degree_to_midi(d)).rstrip("-0123456789")
                           for d in range(7)]
                total = sum(sharps(n) for n in spelled)
                if -7 <= total <= 7:
                    self.assertEqual(k.key_signature()[0], total, (tonic, mode, spelled))

    def test_lowercase_tonic_is_normalised(self):
        self.assertEqual(Key("bb").tonic_name, "Bb")
        self.assertEqual(Key("bb").key_signature(), (-2, 0))

    def test_spelling_follows_scale_letters(self):
        self.assertEqual(Key("D", "minor").spell(73), "C#5")
        self.assertEqual(Key("F", "major").spell(70), "Bb4")
        self.assertEqual(Key("F#", "major").spell(77), "E#5")
        self.assertEqual(Key("Gb", "major").spell(71), "Cb5")
        self.assertEqual(Key("D", "minor").chord_name(4), "A")
        self.assertEqual(Key("Bb", "major").chord_name(3), "Eb")

    def test_names(self):
        self.assertEqual(midi_to_name(60), "C4")
        self.assertEqual(midi_to_name(70, flats=True), "Bb4")
        self.assertEqual(Key("Bb").chord_name(0), "Bb")
        with self.assertRaises(ValueError):
            Key("C", "klingon")


if __name__ == "__main__":
    unittest.main()
