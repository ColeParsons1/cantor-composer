import json
import os
import shutil
import tempfile
import unittest

from cantor.export import piece_to_dict, write_json
from cantor.melody import compose
from cantor.voicelead import Violation


class JsonExportTests(unittest.TestCase):
    def test_dict_mirrors_the_piece(self):
        piece = compose("Bb", "minor", bars=8, seed=6)
        d = piece_to_dict(piece)
        self.assertEqual(d["key"], {"tonic": "Bb", "mode": "minor",
                                    "signature": -5, "minor": True})
        self.assertEqual(len(d["chords"]), 8)
        self.assertEqual(d["chords"][-1]["roman"], "i")
        self.assertEqual([n["pitch"] for n in d["melody"]], piece.melody_line())
        self.assertEqual([n["pitch"] for n in d["bass"]], piece.bass_line())
        self.assertEqual(d["melody"][0]["name"], piece.key.spell(piece.melody[0].pitch))
        self.assertTrue(d["passed"])
        self.assertEqual(d["violations"], [])

    def test_violations_are_listed(self):
        piece = compose("C", "major", bars=4, seed=0)
        d = piece_to_dict(piece, [Violation("parallels", 3, "parallel 5ths into onset 3")])
        self.assertFalse(d["passed"])
        self.assertEqual(d["violations"][0]["rule"], "parallels")

    def test_written_file_is_valid_json(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "p.json")
            piece = compose("F#", "dorian", bars=4, seed=2)
            size = write_json(piece, path)
            self.assertEqual(size, os.path.getsize(path))
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh), piece_to_dict(piece))
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()


class ReportCadenceTests(unittest.TestCase):
    def test_cadence_labels(self):
        from cantor.report import cadence_labels, html_report
        piece = compose("G", "major", bars=16, seed=3)
        self.assertEqual(cadence_labels(piece), {3: "HC", 7: "PAC", 11: "HC", 15: "PAC"})
        page = html_report(piece)
        self.assertEqual(page.count('class="cadence"'), 4)
        self.assertIn("<td>PAC</td>", page)
        self.assertIn("e.code === 'Space'", page)
        # A consequent whose melody does not land on the tonic is imperfect.
        last = [i for i, n in enumerate(piece.melody) if n.start < 8 * 4][-1]
        piece.melody[last] = piece.melody[last]._replace(pitch=71)
        self.assertEqual(cadence_labels(piece)[7], "IAC")
        self.assertEqual(cadence_labels(compose("C", "major", bars=9, seed=1)),
                         {3: "HC", 8: "PAC"})
