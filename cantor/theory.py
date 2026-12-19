"""Pitch, scale, key and chord helpers.

Pitches are MIDI note numbers (C4 = 60). Melodies are generated as *scale
degrees*: integer steps along the key's scale where 0 is the tonic, 7 is the
tonic an octave up, and -1 is the leading tone below. :class:`Key` converts
between degrees and MIDI pitches and builds diatonic triads.
"""

from collections import namedtuple

LETTERS = "CDEFGAB"
PITCH_CLASSES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Interval patterns (semitones above the tonic). "minor" is harmonic minor so
# the dominant chord has a real leading tone; "aeolian" is natural minor.
MODES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 11),
    "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
}

# Semitones from the tonic up to the relative major's tonic (for key signatures).
_RELATIVE_MAJOR = {"major": 0, "minor": 3, "aeolian": 3, "dorian": 10,
                   "phrygian": 8, "lydian": 7, "mixolydian": 5}
_MINORISH = {"minor", "aeolian", "dorian", "phrygian"}
# Letter steps from the tonic to the relative major's tonic (D dorian -> C).
_RELATIVE_LETTER = {"major": 0, "minor": 2, "aeolian": 2, "dorian": -1,
                    "phrygian": -2, "lydian": -3, "mixolydian": -4}
# Sharps (+) / flats (-) of the major key on each natural letter.
_NATURAL_SF = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F": -1}
# Sharps (+) / flats (-) in the key signature of each major key.
_MAJOR_SF = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6,
             1: -5, 8: -4, 3: -3, 10: -2, 5: -1}

Note = namedtuple("Note", "start dur pitch velocity")
Note.__doc__ = "A note: start and dur in beats, MIDI pitch, velocity 1-127."


def parse_pitch_class(name):
    """``'G'`` -> 7, ``'F#'`` -> 6, ``'Bb'`` -> 10."""
    name = name.strip()
    if not name or name[0].upper() not in PITCH_CLASSES:
        raise ValueError("bad key name %r" % name)
    pc = PITCH_CLASSES[name[0].upper()]
    for ch in name[1:]:
        if ch == "#":
            pc += 1
        elif ch == "b":
            pc -= 1
        else:
            raise ValueError("bad key name %r" % name)
    return pc % 12


def midi_to_name(pitch, flats=False):
    names = FLAT_NAMES if flats else SHARP_NAMES
    return "%s%d" % (names[pitch % 12], pitch // 12 - 1)


def interval_class(a, b):
    """Interval between two pitches reduced to 0..11 semitones."""
    return abs(a - b) % 12


class Key(object):
    """A tonic + mode, with degree <-> pitch conversion and diatonic triads."""

    def __init__(self, tonic="C", mode="major"):
        if mode not in MODES:
            raise ValueError("unknown mode %r (choose from %s)"
                             % (mode, ", ".join(sorted(MODES))))
        tonic = tonic.strip()
        self.tonic_name = tonic[:1].upper() + tonic[1:]
        self.tonic_pc = parse_pitch_class(tonic)
        self.mode = mode
        self.scale = MODES[mode]
        # Tonic placed in octave 4 (MIDI 60-71), the melody's home register.
        self.tonic_midi = 60 + self.tonic_pc

    def __repr__(self):
        return "Key(%r, %r)" % (self.tonic_name, self.mode)

    @property
    def name(self):
        return "%s %s" % (self.tonic_name, self.mode)

    @property
    def uses_flats(self):
        return self.key_signature()[0] < 0 or "b" in self.tonic_name[1:]

    def degree_to_midi(self, degree, base=None):
        """Scale degree (0 = tonic, may be negative or > 6) to MIDI pitch."""
        base = self.tonic_midi if base is None else base
        octave, step = divmod(degree, 7)
        return base + 12 * octave + self.scale[step]

    def midi_to_degree(self, pitch, base=None):
        """Inverse of :meth:`degree_to_midi`; ``None`` if not in the scale."""
        base = self.tonic_midi if base is None else base
        octave, semis = divmod(pitch - base, 12)
        if semis not in self.scale:
            return None
        return octave * 7 + self.scale.index(semis)

    def spell(self, pitch):
        """Spell ``pitch`` by its scale-degree letter (C# in D minor, not Db).

        Pitches outside the scale fall back to sharp/flat names following the
        key signature.
        """
        degree = self.midi_to_degree(pitch)
        if degree is None:
            return midi_to_name(pitch, self.uses_flats)
        letter = LETTERS[(LETTERS.index(self.tonic_name[0].upper()) + degree) % 7]
        alter = (pitch - PITCH_CLASSES[letter]) % 12
        if alter > 6:
            alter -= 12
        accidental = {0: "", 1: "#", 2: "##", -1: "b", -2: "bb"}[alter]
        return "%s%s%d" % (letter, accidental, (pitch - alter) // 12 - 1)

    @property
    def leading_tone_pc(self):
        """Pitch class of the leading tone, or None if degree 7 is a whole
        step below the tonic (aeolian, dorian, phrygian, mixolydian)."""
        if self.scale[6] == 11:
            return (self.tonic_pc + 11) % 12
        return None

    def chord_degrees(self, root):
        """Scale degrees of the diatonic triad built on ``root`` (0-6)."""
        return (root, root + 2, root + 4)

    def chord_pcs(self, root):
        """Pitch classes of the triad on scale degree ``root``."""
        return [self.degree_to_midi(d) % 12 for d in self.chord_degrees(root)]

    def chord_quality(self, root):
        r, t, f = [self.degree_to_midi(d) for d in self.chord_degrees(root)]
        third, fifth = t - r, f - r
        return {(4, 7): "maj", (3, 7): "min", (3, 6): "dim",
                (4, 8): "aug"}.get((third, fifth), "?")

    def roman(self, root):
        numerals = ["I", "II", "III", "IV", "V", "VI", "VII"]
        q = self.chord_quality(root)
        n = numerals[root % 7]
        if q in ("min", "dim"):
            n = n.lower()
        return n + {"dim": "\u00b0", "aug": "+"}.get(q, "")

    def chord_name(self, root):
        name = self.spell(self.degree_to_midi(root)).rstrip("-0123456789")
        return name + {"maj": "", "min": "m", "dim": "dim", "aug": "aug"}.get(
            self.chord_quality(root), "")

    def key_signature(self):
        """``(sf, mi)`` for a MIDI key-signature meta event.

        The count follows the tonic's spelling, so Gb major has six flats and
        F# major six sharps, C# major seven sharps and Db major five flats.
        Theoretical keys that would need more than seven (G# major, Fb
        major) fall back to their enharmonic equivalent's signature.
        """
        mi = 1 if self.mode in _MINORISH else 0
        rel = (self.tonic_pc + _RELATIVE_MAJOR[self.mode]) % 12
        letter = LETTERS[(LETTERS.index(self.tonic_name[0])
                          + _RELATIVE_LETTER[self.mode]) % 7]
        alter = (rel - PITCH_CLASSES[letter]) % 12
        if alter > 6:
            alter -= 12
        sf = _NATURAL_SF[letter] + 7 * alter
        if not -7 <= sf <= 7:
            sf = _MAJOR_SF[rel]
        return sf, mi
