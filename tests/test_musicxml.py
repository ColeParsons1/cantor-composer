import os
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET

from cantor.melody import compose
from cantor.musicxml import (DIVISIONS, piece_to_musicxml, pitch_of,
                             spelled_parts, write_musicxml)


def parse(piece):
    text = piece_to_musicxml(piece)
    body = text.split("\n", 2)[2]  # drop the XML declaration and DOCTYPE
    return ET.fromstring(body)


def part_notes(part):
    """[(measure number, midi pitch, divisions, type, dotted)]"""
    out = []
    for m in part.findall("measure"):
        for n in m.findall("note"):
            p = n.find("pitch")
            alter = int(p.findtext("alter", "0"))
            midi = pitch_of(p.findtext("step"), alter, int(p.findtext("octave")))
            out.append((int(m.get("number")), midi, int(n.findtext("duration")),
                        n.findtext("type"), n.find("dot") is not None))
    return out


class MusicXmlTests(unittest.TestCase):
    def test_spelled_parts(self):
        self.assertEqual(spelled_parts("C#5"), ("C", 1, 5))
        self.assertEqual(spelled_parts("Bbb3"), ("B", -2, 3))
        self.assertEqual(spelled_parts("F##4"), ("F", 2, 4))
        self.assertEqual(pitch_of("C", -1, 5), 71)   # Cb5 = B4
        self.assertEqual(pitch_of("B", 1, 3), 60)    # B#3 = C4

    def test_round_trip_pitches_and_durations(self):
        for tonic, mode, seed in (("G", "major", 3), ("Gb", "major", 5),
                                  ("D", "minor", 11), ("C#", "dorian", 2)):
            piece = compose(tonic, mode, bars=8, seed=seed)
            root = parse(piece)
            parts = root.findall("part")
            self.assertEqual([p.get("id") for p in parts], ["P1", "P2"])
            for part, notes in zip(parts, (piece.melody, piece.bass)):
                got = part_notes(part)
                self.assertEqual([g[1] for g in got], [n.pitch for n in notes])
                self.assertEqual([g[2] for g in got],
                                 [int(n.dur * DIVISIONS) for n in notes])
                self.assertEqual([g[0] for g in got],
                                 [int(n.start // 4) + 1 for n in notes])
                # Every measure holds exactly one 4/4 bar.
                per_bar = {}
                for bar, _, divs, _, _ in got:
                    per_bar[bar] = per_bar.get(bar, 0) + divs
                self.assertEqual(per_bar, {b: 4 * DIVISIONS for b in range(1, 9)})

    def test_key_signature_clef_and_types(self):
        piece = compose("Gb", "major", bars=4, seed=1)
        root = parse(piece)
        p1, p2 = root.findall("part")
        attrs = p1.find("measure/attributes")
        self.assertEqual(attrs.findtext("key/fifths"), "-6")
        self.assertEqual(attrs.findtext("clef/sign"), "G")
        self.assertEqual(p2.find("measure/attributes/clef/sign").text, "F")
        self.assertEqual(p1.find("measure/direction/sound").get("tempo"), "96")
        # Spelled with flats, never sharps, in Gb major.
        alters = [int(a.text) for a in root.iter("alter")]
        self.assertTrue(alters and all(a < 0 for a in alters))
        # Last note of the melody is a whole note.
        last = part_notes(p1)[-1]
        self.assertEqual((last[3], last[4]), ("whole", False))

    def test_write_to_disk(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "s.musicxml")
            size = write_musicxml(compose("C", "major", bars=2, seed=0), path)
            self.assertEqual(size, os.path.getsize(path))
            with open(path, encoding="utf-8") as fh:
                self.assertTrue(fh.read().startswith('<?xml version="1.0"'))
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
