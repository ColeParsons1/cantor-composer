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
