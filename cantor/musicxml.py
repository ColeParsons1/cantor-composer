"""MusicXML 3.1 (partwise) export: melody on a treble staff, bass on a bass staff.

Notes are spelled with :meth:`cantor.theory.Key.spell`, so the exported score
uses the same letters as the text report (C# in D minor, Cb in Gb major).
Durations are written in divisions of an eighth note; every Cantor rhythm
(eighths, quarters, dotted quarters, halves, whole notes) maps to a single
notated value, so no ties are needed.
"""

import re
import xml.etree.ElementTree as ET

from .melody import BEATS_PER_BAR

DIVISIONS = 2  # per quarter note: an eighth is 1 division
_TYPES = {1: ("eighth", False), 2: ("quarter", False), 3: ("quarter", True),
          4: ("half", False), 6: ("half", True), 8: ("whole", False)}
_ALTER = {"": 0, "#": 1, "##": 2, "b": -1, "bb": -2}
_SPELLED = re.compile(r"^([A-G])(#{1,2}|b{1,2})?(-?\d+)$")
_STEP_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def spelled_parts(name):
    """``'C#5'`` -> ``('C', 1, 5)``."""
    m = _SPELLED.match(name)
    if not m:
        raise ValueError("cannot parse spelled pitch %r" % name)
    return m.group(1), _ALTER[m.group(2) or ""], int(m.group(3))


def pitch_of(step, alter, octave):
    """MIDI number of a MusicXML pitch (inverse of the spelling)."""
    return 12 * (octave + 1) + _STEP_PC[step] + alter


def _sub(parent, tag, text=None, **attrs):
    el = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        el.text = str(text)
    return el


def _note(measure, key, n):
    divs = int(round(n.dur * DIVISIONS))
    if divs not in _TYPES:
        raise ValueError("duration %s beats has no single notated value" % n.dur)
    kind, dotted = _TYPES[divs]
    note = _sub(measure, "note")
    pitch = _sub(note, "pitch")
    step, alter, octave = spelled_parts(key.spell(n.pitch))
    _sub(pitch, "step", step)
    if alter:
        _sub(pitch, "alter", alter)
    _sub(pitch, "octave", octave)
    _sub(note, "duration", divs)
    _sub(note, "type", kind)
    if dotted:
        _sub(note, "dot")


def piece_to_musicxml(piece):
    """Return the score as a MusicXML string."""
    key = piece.key
    root = ET.Element("score-partwise", version="3.1")
    work = _sub(root, "work")
    _sub(work, "work-title", piece.title or "Cantor: %s, seed %d" % (key.name, piece.seed))
    plist = _sub(root, "part-list")
    voices = [("P1", "Melody", piece.melody, ("G", 2)),
              ("P2", "Bass", piece.bass, ("F", 4))]
    for pid, name, _, _ in voices:
        sp = _sub(plist, "score-part", id=pid)
        _sub(sp, "part-name", name)
    sf, mi = key.key_signature()
    for pid, _, notes, (sign, line) in voices:
        part = _sub(root, "part", id=pid)
        by_bar = [[] for _ in range(piece.bars)]
        for n in notes:
            by_bar[int(n.start // BEATS_PER_BAR)].append(n)
        for bar, bar_notes in enumerate(by_bar):
            m = _sub(part, "measure", number=bar + 1)
            if bar == 0:
                attrs = _sub(m, "attributes")
                _sub(attrs, "divisions", DIVISIONS)
                k = _sub(attrs, "key")
                _sub(k, "fifths", sf)
                _sub(k, "mode", "minor" if mi else "major")
                t = _sub(attrs, "time")
                _sub(t, "beats", BEATS_PER_BAR)
                _sub(t, "beat-type", 4)
                clef = _sub(attrs, "clef")
                _sub(clef, "sign", sign)
                _sub(clef, "line", line)
                if pid == "P1":
                    d = _sub(m, "direction", placement="above")
                    dt = _sub(d, "direction-type")
                    met = _sub(dt, "metronome")
                    _sub(met, "beat-unit", "quarter")
                    _sub(met, "per-minute", piece.tempo)
                    _sub(d, "sound", tempo=piece.tempo)
            for n in sorted(bar_notes, key=lambda x: x.start):
                _note(m, key, n)
            if bar == piece.bars - 1:
                bl = _sub(m, "barline", location="right")
                _sub(bl, "bar-style", "light-heavy")
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    return ('<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
            '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 '
            'Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">\n'
            + body + "\n")


def write_musicxml(piece, path):
    text = piece_to_musicxml(piece)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return len(text.encode("utf-8"))
