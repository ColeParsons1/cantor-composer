"""Two-voice voice leading: a rule checker and a bass-line generator.

Rules (all machine-checkable, see :func:`check_lines`):

``range``           every note of a voice lies inside that voice's range
``max_leap``        no melodic interval larger than the voice's limit
``leap_resolution`` in the upper voice, a leap larger than a perfect 4th must
                    be followed by a step (1-2 semitones) in the opposite
                    direction
``outline``         two successive leaps in the same direction must not
                    outline a dissonance: a tritone, a 7th or more than
                    an octave
``parallels``       no parallel perfect 5ths or octaves/unisons: two
                    successive vertical intervals that are both P5 (or both
                    P8/P1) while both voices move in the same direction
``hidden``          no hidden (direct) 5ths or octaves: both voices move in
                    the same direction into a perfect 5th or octave from a
                    different interval while the upper voice leaps (more
                    than a whole step)
``crossing``        the lower voice never sounds above the upper voice
``augmented_2nd``   (key-aware, see :func:`check_augmented_seconds`) no
                    melodic step between adjacent scale degrees that spans
                    three semitones (b6 to #7 in harmonic minor)
``leading_tone``    (key-aware, see :func:`check_leading_tone`) a melodic
                    leading tone rises to the tonic, unless the line keeps
                    descending by step

The bass generator chooses one chord tone per harmonic onset with a Viterbi
search, so the result is the smoothest line that satisfies every rule against
the melody (or ``None`` if no such line exists).
"""

from collections import namedtuple

Violation = namedtuple("Violation", "rule index message")


class Rules(object):
    """Tunable limits for the checker; defaults suit soprano + bass."""

    def __init__(self, upper_range=(60, 84), lower_range=(40, 62),
                 upper_max_leap=9, lower_max_leap=12, leap_threshold=5):
        self.upper_range = upper_range
        self.lower_range = lower_range
        self.upper_max_leap = upper_max_leap
        self.lower_max_leap = lower_max_leap
        # A leap is any interval strictly larger than this many semitones.
        self.leap_threshold = leap_threshold


DEFAULT_RULES = Rules()


def check_range(line, lo, hi, voice="upper"):
    return [Violation("range", i, "%s note %d outside %d..%d" % (voice, p, lo, hi))
            for i, p in enumerate(line) if not lo <= p <= hi]


def check_max_leap(line, limit, voice="upper"):
    out = []
    for i in range(1, len(line)):
        leap = abs(line[i] - line[i - 1])
        if leap > limit:
            out.append(Violation("max_leap", i, "%s leaps %d semitones (max %d)"
                                 % (voice, leap, limit)))
    return out


def check_leap_resolution(line, threshold=5):
    """A leap > ``threshold`` must be followed by an opposite-direction step."""
    out = []
    for i in range(1, len(line) - 1):
        leap = line[i] - line[i - 1]
        if abs(leap) > threshold:
            nxt = line[i + 1] - line[i]
            if not (1 <= abs(nxt) <= 2 and (nxt > 0) != (leap > 0)):
                out.append(Violation(
                    "leap_resolution", i + 1,
                    "leap of %+d not resolved by a contrary step (got %+d)"
                    % (leap, nxt)))
    return out


DISSONANT_SPANS = (6, 10, 11)  # tritone, minor 7th, major 7th


def outlines_dissonance(a, b, c):
    """True if a->b->c are two same-direction leaps spanning a dissonance."""
    first, second = b - a, c - b
    if abs(first) <= 2 or abs(second) <= 2 or (first > 0) != (second > 0):
        return False
    span = abs(c - a)
    return span in DISSONANT_SPANS or span > 12


def check_outline(line):
    out = []
    for i in range(2, len(line)):
        if outlines_dissonance(line[i - 2], line[i - 1], line[i]):
            out.append(Violation("outline", i, "leaps %+d %+d outline a %d-semitone "
                                 "span" % (line[i - 1] - line[i - 2],
                                           line[i] - line[i - 1],
                                           abs(line[i] - line[i - 2]))))
    return out


def is_parallel_perfect(u0, l0, u1, l1):
    """True if (u0,l0)->(u1,l1) is a parallel 5th or octave/unison."""
    du, dl = u1 - u0, l1 - l0
    if du == 0 or dl == 0 or (du > 0) != (dl > 0):
        return False
    i0, i1 = (u0 - l0) % 12, (u1 - l1) % 12
    return (i0 == 7 and i1 == 7) or (i0 == 0 and i1 == 0)


def is_hidden_perfect(u0, l0, u1, l1):
    """True if (u0,l0)->(u1,l1) approaches a P5/P8 directly with an upper leap.

    Parallel perfects (same interval before and after) are reported by
    :func:`is_parallel_perfect` instead.
    """
    du, dl = u1 - u0, l1 - l0
    if du == 0 or dl == 0 or (du > 0) != (dl > 0) or abs(du) <= 2:
        return False
    i0, i1 = (u0 - l0) % 12, (u1 - l1) % 12
    return i1 in (0, 7) and i0 != i1


def check_hidden(upper, lower):
    out = []
    for i in range(1, min(len(upper), len(lower))):
        if is_hidden_perfect(upper[i - 1], lower[i - 1], upper[i], lower[i]):
            kind = "5th" if (upper[i] - lower[i]) % 12 == 7 else "octave"
            out.append(Violation("hidden", i, "hidden %s into onset %d "
                                 "(similar motion, upper leaps %+d)"
                                 % (kind, i, upper[i] - upper[i - 1])))
    return out


def check_parallels(upper, lower):
    out = []
    for i in range(1, min(len(upper), len(lower))):
        if is_parallel_perfect(upper[i - 1], lower[i - 1], upper[i], lower[i]):
            kind = "5ths" if (upper[i] - lower[i]) % 12 == 7 else "octaves"
            out.append(Violation("parallels", i, "parallel %s into onset %d"
                                 % (kind, i)))
    return out


def check_crossing(upper, lower):
    return [Violation("crossing", i, "lower %d above upper %d" % (l, u))
            for i, (u, l) in enumerate(zip(upper, lower)) if l > u]


def check_sustained_crossing(upper_notes, lower_notes):
    """Crossing between onsets: an upper note that starts while a lower note
    is still sounding must not be below it.

    Works on note objects (``start``, ``dur``, ``pitch``); notes that start
    together with a lower note are left to :func:`check_crossing`. The index
    is the upper note's index.
    """
    out = []
    lower_starts = set(n.start for n in lower_notes)
    for i, u in enumerate(upper_notes):
        if u.start in lower_starts:
            continue
        for low in lower_notes:
            if low.start < u.start < low.start + low.dur and low.pitch > u.pitch:
                out.append(Violation(
                    "crossing", i, "upper %d at beat %g dips below sustained "
                    "lower %d" % (u.pitch, u.start, low.pitch)))
                break
    return out


def check_leading_tone(line, leading_pc):
    """The leading tone (pitch class ``leading_pc``) must resolve up a
    semitone to the tonic, or continue down by step as part of a descending
    line. ``leading_pc=None`` (modes without a leading tone) disables it.
    """
    if leading_pc is None:
        return []
    out = []
    for i in range(len(line) - 1):
        if line[i] % 12 != leading_pc:
            continue
        nxt = line[i + 1] - line[i]
        if nxt == 1 or -2 <= nxt <= -1:
            continue
        out.append(Violation("leading_tone", i + 1,
                             "leading tone %d moves %+d instead of rising to "
                             "the tonic" % (line[i], nxt)))
    return out


def check_augmented_seconds(line, degree_of):
    """Flag melodic augmented 2nds: adjacent scale degrees 3 semitones apart.

    ``degree_of(pitch)`` maps a pitch to its scale degree (or None).
    """
    out = []
    for i in range(1, len(line)):
        a, b = degree_of(line[i - 1]), degree_of(line[i])
        if a is None or b is None:
            continue
        if abs(b - a) == 1 and abs(line[i] - line[i - 1]) == 3:
            out.append(Violation("augmented_2nd", i, "augmented 2nd %d -> %d"
                                 % (line[i - 1], line[i])))
    return out


def check_lines(upper, lower, rules=DEFAULT_RULES, upper_full=None):
    """Check two aligned voices (one pitch per harmonic onset).

    ``upper_full`` is the complete melody line used for the single-voice
    rules (range, max leap, leap resolution); ``upper`` is the melody sampled
    at the bass onsets and is used for the two-voice rules.
    """
    full = upper if upper_full is None else upper_full
    v = []
    v += check_range(full, rules.upper_range[0], rules.upper_range[1], "upper")
    v += check_range(lower, rules.lower_range[0], rules.lower_range[1], "lower")
    v += check_max_leap(full, rules.upper_max_leap, "upper")
    v += check_max_leap(lower, rules.lower_max_leap, "lower")
    v += check_leap_resolution(full, rules.leap_threshold)
    v += check_outline(full)
    v += check_parallels(upper, lower)
    v += check_hidden(upper, lower)
    v += check_crossing(upper, lower)
    return v


def bass_candidates(key, root, rules=DEFAULT_RULES):
    """``(pitch, cost)`` chord tones in the bass range; roots are cheapest."""
    pcs = key.chord_pcs(root)
    role_cost = {pcs[0]: 0.0, pcs[1]: 1.5, pcs[2]: 2.5}
    lo, hi = rules.lower_range
    return [(p, role_cost[p % 12]) for p in range(lo, hi + 1) if p % 12 in role_cost]


def generate_bass(key, onsets, rules=DEFAULT_RULES, final_root=True,
                  force_root=()):
    """Pick a bass pitch for each onset.

    ``onsets`` is a list of ``(chord_root_degree, melody_pitch, strong)``.
    Strong onsets (downbeats) pay extra for non-root tones; onsets whose
    index is in ``force_root`` (cadential chords) must use the root. Returns
    a list of pitches or ``None`` if every line breaks a rule.
    """
    if not onsets:
        return []
    layers = []
    for idx, (root, mel, strong) in enumerate(onsets):
        cands = []
        for p, cost in bass_candidates(key, root, rules):
            if p > mel:
                continue  # crossing
            if (mel - p) % 12 == 0 and mel - p < 12:
                continue  # avoid unisons with the melody
            if strong:
                cost *= 2.0
            if idx == len(onsets) - 1 and final_root and cost > 0:
                continue
            if idx in force_root and cost > 0:
                continue
            # Prefer a bass that sits roughly an octave-and-a-bit below.
            cost += abs((mel - p) - 19) * 0.05
            cands.append((p, cost))
        layers.append(cands)
        if not cands:
            return None

    # Viterbi: best[i][p] = (total cost, previous pitch)
    best = [{p: (c, None) for p, c in layers[0]}]
    for i in range(1, len(layers)):
        mel_prev, mel_cur = onsets[i - 1][1], onsets[i][1]
        cur = {}
        for p, c in layers[i]:
            choice = None
            for q, (qc, _) in best[i - 1].items():
                leap = abs(p - q)
                if leap > rules.lower_max_leap:
                    continue
                if is_parallel_perfect(mel_prev, q, mel_cur, p):
                    continue
                if is_hidden_perfect(mel_prev, q, mel_cur, p):
                    continue
                total = qc + c + leap * 0.35 + (2.5 if leap == 0 else 0.0)
                if choice is None or total < choice[0] or (
                        total == choice[0] and q < choice[1]):
                    choice = (total, q)
            if choice is not None:
                cur[p] = choice
        if not cur:
            return None
        best.append(cur)
    # Backtrack from the cheapest final state (ties -> lowest pitch).
    p = min(best[-1], key=lambda k: (best[-1][k][0], k))
    line = [p]
    for i in range(len(best) - 1, 0, -1):
        p = best[i][p][1]
        line.append(p)
    return line[::-1]
