"""The committed samples are exactly what the README command produces."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CMD = ["-m", "cantor", "--key", "G", "--mode", "major", "--seed", "3",
       "--bars", "16", "--out", "piece.mid", "--report", "piece.html",
       "--musicxml", "piece.musicxml", "--quiet"]


def render(cwd, hashseed):
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONHASHSEED=str(hashseed))
    subprocess.run([sys.executable, "-B"] + CMD, cwd=cwd, env=env, check=True,
                   stdout=subprocess.DEVNULL, timeout=120)
    out = {}
    for name in ("piece.mid", "piece.html", "piece.musicxml"):
        with open(os.path.join(cwd, name), "rb") as fh:
            out[name] = fh.read()
    return out


class SampleTests(unittest.TestCase):
    def test_samples_regenerate_byte_identically(self):
        tmp = tempfile.mkdtemp()
        try:
            fresh = render(tmp, 0)
            for name, data in fresh.items():
                with open(os.path.join(ROOT, name), "rb") as fh:
                    self.assertEqual(fh.read(), data, name)
        finally:
            shutil.rmtree(tmp)

    def test_output_does_not_depend_on_hash_randomisation(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        try:
            self.assertEqual(render(a, 1), render(b, 4242))
        finally:
            shutil.rmtree(a)
            shutil.rmtree(b)


if __name__ == "__main__":
    unittest.main()
