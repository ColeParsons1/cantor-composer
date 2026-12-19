"""Phrase-structured melody generation and whole-piece composition.

A piece is built in four steps, all driven by one seeded ``random.Random``:

1. **Harmony plan**: 4-bar phrases alternate between an antecedent that ends
   on V (half cadence) and a consequent that ends V-I (authentic cadence).
   The final phrase is always a consequent.
2. **Rhythm**: each bar draws a 4/4 rhythm pattern; phrase endings use
   patterns that finish on a long note and the last bar is a whole note.
3. **Melody**: a Markov chain over scale-step intervals proposes each note.
   Proposals are filtered by the voice-leading rules (range, max leap, leap
   resolution), downbeats must be chord tones, and the final cadence is forced
   to approach the tonic by step.
4. **Bass**: :func:`cantor.voicelead.generate_bass` adds a rule-abiding bass
   with two notes per bar.

If any step dead-ends, the attempt is discarded and the next attempt (with a
derived seed) is tried, so the result is always deterministic for a seed.
"""

import random

from .markov import CORPUS, MarkovChain
from .theory import Key, Note
from .voicelead import (DEFAULT_RULES, Violation, check_augmented_seconds,
                        check_leading_tone, check_lines,
                        check_sustained_crossing, outlines_dissonance,
                        generate_bass)

ANTECEDENTS = [(0, 3, 1, 4), (0, 5, 3, 4), (0, 4, 5, 4), (0, 3, 0, 4), (0, 1, 4, 4)]
CONSEQUENTS = [(0, 3, 4, 0), (5, 1, 4, 0), (0, 5, 4, 0), (3, 1, 4, 0)]

RHYTHMS = [
    (1, 1, 1, 1), (2, 1, 1), (1, 1, 2), (1.5, 0.5, 1, 1), (0.5, 0.5, 1, 1, 1),
    (1, 0.5, 0.5, 1, 1), (1, 1, 0.5, 0.5, 1), (0.5, 0.5, 0.5, 0.5, 1, 1), (2, 2),
]
CADENCE_RHYTHMS = [(1, 1, 2), (2, 2), (1.5, 0.5, 2), (0.5, 0.5, 1, 2)]
FINAL_RHYTHM = (4,)

BEATS_PER_BAR = 4
# Velocity offset per bar of a 4-bar phrase: swell towards the third bar,
# relax into the cadence.
PHRASE_ARCH = (-6, 2, 10, -2)
MOTIF_PROB = 0.85  # chance of restating each motif interval when allowed
BAR_RETRIES = 12  # tries per bar before an attempt is abandoned


# Semitone interval -> nearest diatonic step count, for training on melodies
# whose key is unknown (from MIDI files).
_SEMITONE_STEPS = (0, 1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 6, 7)


def semitones_to_steps(pitches):
    """Interval sequence in scale steps for a pitch line; leaps beyond an
    octave split the sequence (they are not idiomatic melody)."""
    runs, cur = [], []
    for a, b in zip(pitches, pitches[1:]):
        d = b - a
        if abs(d) > 12:
            if cur:
                runs.append(cur)
            cur = []
            continue
        step = _SEMITONE_STEPS[abs(d)]
        cur.append(step if d >= 0 else -step)
    if cur:
        runs.append(cur)
    return runs


def interval_chain(order=2, extra_lines=()):
    """Markov chain over scale-step intervals of the built-in corpus.

    ``extra_lines`` are additional melodies as MIDI pitch lists (e.g. read
    from MIDI files with :func:`cantor.midi.melody_from_midi`); their
    intervals are mapped to scale steps and added to the training data.
    """
    chain = MarkovChain(order)
    for tune in CORPUS.values():
        chain.train([b - a for a, b in zip(tune, tune[1:])])
    for line in extra_lines:
        for run in semitones_to_steps(line):
            chain.train(run)
    return chain


def phrase_ends(bars):
    """``[(last_bar_index, kind), ...]`` for the phrases of a ``bars``-bar piece.

    Phrases are 4 bars; ``kind`` alternates antecedent / consequent and the
    final phrase is always a consequent. A final phrase of 2-3 bars keeps
    its cadential tail; a lone final bar is folded into the previous phrase
    (which becomes a 5-bar consequent) because one bar cannot hold V-I.
    """
    if bars < 1:
        return []
    n = (bars + 3) // 4
    if bars % 4 == 1 and bars > 1:
        n -= 1
    out = []
    for ph in range(n):
        last = ph == n - 1
        kind = "consequent" if (last or ph % 2 == 1) else "antecedent"
        out.append((bars - 1 if last else 4 * ph + 3, kind))
    return out


def cadence_bars(bars):
    """Bar indices whose chord must be in root position: the V that ends
    each antecedent (half cadence), and the V-I that ends each consequent
    (authentic cadence)."""
    out = set()
    for end, kind in phrase_ends(bars):
        if kind == "antecedent":
            out.add(end)
        else:
            out.update(b for b in (end - 1, end) if b >= 0)
    return out


def check_cadences(piece):
    """Verify every phrase ending forms the cadence the plan intends.

    Half cadence: an antecedent's last bar is V with the root in the bass.
    Authentic cadence: a consequent ends V-I, both chords in root position on
    their downbeats, and the final phrase's melody ends on the tonic.
    """
    key, chords = piece.key, piece.chords
    v = []
    downbeat_bass = {}
    for n in piece.bass:
        if n.start % BEATS_PER_BAR == 0:
            downbeat_bass[int(n.start // BEATS_PER_BAR)] = n.pitch
    for end, kind in phrase_ends(piece.bars):
        if kind == "antecedent":
            want = [(end, 4)]
        elif end >= 1:
            want = [(end - 1, 4), (end, 0)]
        else:
            want = [(end, 0)]
        for bar, root in want:
            label = "half" if kind == "antecedent" else "authentic"
            if chords[bar] != root:
                v.append(Violation("cadence", bar, "%s cadence: bar %d is %s, "
                                   "expected %s" % (label, bar + 1, key.roman(chords[bar]),
                                                    key.roman(root))))
            elif downbeat_bass.get(bar, -1) % 12 != key.chord_pcs(root)[0]:
                v.append(Violation("cadence", bar, "%s cadence: %s in bar %d is "
                                   "not in root position" % (label, key.roman(root), bar + 1)))
    if piece.melody and piece.melody[-1].pitch % 12 != key.tonic_pc:
        v.append(Violation("cadence", piece.bars - 1, "melody does not end on the tonic"))
    return v


def plan_harmony(bars, rng):
    """Return one chord root (scale degree 0-6) per bar."""
    if bars % 4 == 1 and bars > 1:
        # A lone final bar would overwrite the previous phrase's tonic with
        # V; instead stretch that phrase's dominant over two bars (V V I).
        chords = plan_harmony(bars - 1, rng)
        return chords[:-1] + [4, 0]
    chords = []
    n_phrases = (bars + 3) // 4
    for ph in range(n_phrases):
        last = ph == n_phrases - 1
        table = CONSEQUENTS if (last or ph % 2 == 1) else ANTECEDENTS
        chords.extend(rng.choice(table))
    if bars % 4:
        # Truncated final phrase: keep its cadential tail.
        tail = list(rng.choice(CONSEQUENTS))[-(bars % 4):]
        chords = chords[:bars - bars % 4] + tail
    chords = chords[:bars]
    chords[-1] = 0
    if bars >= 2:
        chords[-2] = 4
    return chords


def motif_source(bar, bars):
    """Bar whose opening motif ``bar`` restates, or None.

    Each consequent phrase that answers an antecedent (bars 4, 12, 20, ...)
    opens with the antecedent's first-bar rhythm and, where the rules allow,
    its intervals: a parallel period. The final bar is never a restatement.
    """
    if bar % 8 == 4 and bar < bars - 1:
        return bar - 4
    return None


def plan_rhythm(bars, rng):
    out = []
    for b in range(bars):
        src = motif_source(b, bars)
        if b == bars - 1:
            out.append(FINAL_RHYTHM)
        elif src is not None:
            out.append(out[src])
        elif b % 4 == 3:
            out.append(rng.choice(CADENCE_RHYTHMS))
        else:
            out.append(rng.choice(RHYTHMS))
    return out


class Piece(object):
    """A composed two-voice piece (melody + bass) in 4/4."""

    def __init__(self, key, chords, melody, bass, tempo=96, seed=0, order=2,
                 attempts=1):
        self.key = key
        self.chords = chords
        self.melody = melody
        self.bass = bass
        self.tempo = tempo
        self.seed = seed
        self.order = order
        self.attempts = attempts
        self.title = None  # optional user title for exports

    @property
    def bars(self):
        return len(self.chords)

    @property
    def total_beats(self):
        return self.bars * BEATS_PER_BAR

    def melody_line(self):
        return [n.pitch for n in self.melody]

    def bass_line(self):
        return [n.pitch for n in self.bass]

    def melody_at(self, beat):
        return sounding_at(self.melody, beat)

    def upper_at_bass_onsets(self):
        return [self.melody_at(n.start) for n in self.bass]

    def bar_strings(self):
        """Human-readable melody per bar, e.g. ``'G4 A4 B4 D5'``."""
        bars = [[] for _ in range(self.bars)]
        for n in self.melody:
            bars[int(n.start // BEATS_PER_BAR)].append(self.key.spell(n.pitch))
        return [" ".join(b) for b in bars]


def melody_at_or_before(notes, beat):
    """Pitch sounding at ``beat``; across a rest, the last note before it
    (or the first note if the melody has not started yet)."""
    best = None
    for n in notes:
        if n.start <= beat < n.start + n.dur:
            return n.pitch
        if n.start <= beat and (best is None or n.start >= best.start):
            best = n
    if best is None:
        if not notes:
            raise ValueError("empty melody")
        best = min(notes, key=lambda n: n.start)
    return best.pitch


def sounding_at(notes, beat):
    for n in notes:
        if n.start <= beat < n.start + n.dur:
            return n.pitch
    raise ValueError("no note sounding at beat %s" % beat)


def check_voices(key, melody, bass, rules=DEFAULT_RULES):
    """Every rule that needs only the two voices and the key (no harmony
    plan): the two-voice rules at bass onsets, crossing under held notes,
    leading-tone resolution and augmented 2nds."""
    upper = [melody_at_or_before(melody, n.start) for n in bass]
    line = [n.pitch for n in melody]
    v = check_lines(upper, [n.pitch for n in bass], rules, upper_full=line)
    # Melody notes between bass onsets must stay above the held bass too.
    v += check_sustained_crossing(melody, bass)
    v += check_leading_tone(line, key.leading_tone_pc)
    return v + check_augmented_seconds(line, key.midi_to_degree)


def check_piece(piece, rules=DEFAULT_RULES):
    """Run every voice-leading rule on ``piece``; returns a list of violations."""
    return check_voices(piece.key, piece.melody, piece.bass, rules) + check_cadences(piece)


def _make_melody(key, chords, rhythms, chain, rng, rules):
    lo, hi = rules.upper_range
    thr = rules.leap_threshold
    tonics = [d for d in range(-14, 22, 7) if lo <= key.degree_to_midi(d) <= hi]
    lt_pc = key.leading_tone_pc
    notes = []
    degrees = []
    intervals = []
    total = sum(len(r) for r in rhythms)

    def fill_bar(bar, root, pattern):
        chord_pcs = set(key.chord_pcs(root))
        pos = 0.0
        motif = None
        src = motif_source(bar, len(chords))
        if src is not None and rhythms[src] == pattern:
            lo_t, hi_t = src * BEATS_PER_BAR, (src + 1) * BEATS_PER_BAR
            model = [key.midi_to_degree(n.pitch) for n in notes if lo_t <= n.start < hi_t]
            motif = [None] + [b - a for a, b in zip(model, model[1:])]
        for j, dur in enumerate(pattern):
            idx = len(degrees)
            is_last = idx == total - 1
            is_penult = idx == total - 2
            downbeat = pos == 0
            strong = pos == 2
            start = bar * BEATS_PER_BAR + pos

            def allowed(d):
                p = key.degree_to_midi(d)
                if not lo <= p <= hi:
                    return False
                if downbeat and p % 12 not in chord_pcs:
                    return False
                if degrees:
                    prev_p = key.degree_to_midi(degrees[-1])
                    leap = p - prev_p
                    if prev_p % 12 == lt_pc and not (leap == 1 or -2 <= leap <= -1):
                        return False
                    if abs(d - degrees[-1]) == 1 and abs(leap) == 3:
                        return False  # augmented 2nd
                    if abs(leap) > rules.upper_max_leap:
                        return False
                    if len(degrees) >= 2:
                        before = key.degree_to_midi(degrees[-2])
                        if outlines_dissonance(before, prev_p, p):
                            return False
                        last_leap = prev_p - before
                        if abs(last_leap) > thr:
                            if not (1 <= abs(leap) <= 2 and (leap > 0) != (last_leap > 0)):
                                return False
                if is_penult and not any(
                        1 <= abs(key.degree_to_midi(t) - p) <= 2 for t in tonics):
                    return False
                if is_last and d not in tonics:
                    return False
                return True

            if not degrees:
                opts = [d for d in (0, 2, 4, 7, -3) if allowed(d)]
                if not opts:
                    return False
                d = rng.choice(opts)
            elif is_last:
                opts = [t for t in tonics if allowed(t)]
                if not opts:
                    return False
                d = min(opts, key=lambda t: abs(t - degrees[-1]))
            else:
                prev = degrees[-1]

                def weight(step, w):
                    d = prev + step
                    if not allowed(d):
                        return 0
                    p = key.degree_to_midi(d)
                    if strong and p % 12 in chord_pcs:
                        w *= 3.0
                    if step == 0:
                        w *= 0.5
                    if abs(step) >= 3:
                        w *= 0.6
                    if abs(p - key.degree_to_midi(prev)) == 6:
                        return 0  # no melodic tritones
                    return w

                step = None
                if motif and motif[j] is not None and rng.random() < MOTIF_PROB \
                        and weight(motif[j], 1.0) > 0:
                    step = motif[j]  # restate the opening motif
                for k in range(min(chain.order, len(intervals)), -1, -1):
                    if step is not None:
                        break
                    hist = intervals[-k:] if k else []
                    step = chain.choose(rng, hist, weight)
                    if step is not None:
                        break
                if step is None:
                    opts = [s for s in range(-5, 6) if allowed(prev + s)]
                    if not opts:
                        return False
                    step = rng.choice(opts)
                d = prev + step
            if degrees:
                intervals.append(d - degrees[-1])
            degrees.append(d)
            vel = (96 if downbeat else (84 if strong else 72)) + PHRASE_ARCH[bar % 4]
            if is_last:
                vel = 90
            notes.append(Note(start, float(dur), key.degree_to_midi(d), vel))
            pos += dur
        return True

    # A dead end discards only the current bar, which is retried with fresh
    # random choices; if a bar keeps failing, the previous bar is redone too
    # (bounded backtracking). Everything still draws from the one seeded rng,
    # so the result stays deterministic, and long pieces no longer hinge on
    # every one of hundreds of bars succeeding first time.
    marks = []          # len(degrees) at the start of each placed bar
    tries = [0] * len(chords)
    budget = BAR_RETRIES * 4 * len(chords)
    bar = 0
    while bar < len(chords):
        if budget <= 0:
            return None
        budget -= 1
        mark = len(degrees)
        if fill_bar(bar, chords[bar], rhythms[bar]):
            marks.append(mark)
            bar += 1
            continue
        del notes[mark:], degrees[mark:]
        del intervals[max(0, mark - 1):]
        tries[bar] += 1
        if tries[bar] >= BAR_RETRIES:
            if bar == 0:
                return None
            tries[bar] = 0
            bar -= 1
            mark = marks.pop()
            del notes[mark:], degrees[mark:]
            del intervals[max(0, mark - 1):]
    return notes


def compose(tonic="C", mode="major", bars=16, seed=0, order=2, tempo=96,
            rules=DEFAULT_RULES, max_attempts=500, training=()):
    """Compose a two-voice piece. Deterministic for identical arguments.

    ``training`` is an optional list of extra melodies (MIDI pitch lists)
    added to the Markov corpus.
    """
    if bars < 1:
        raise ValueError("bars must be >= 1")
    if isinstance(tempo, bool) or not isinstance(tempo, (int, float)) or not tempo > 0:
        raise ValueError("tempo must be a positive number of bpm")
    key = Key(tonic, mode)
    chain = interval_chain(order, training)
    for attempt in range(max_attempts):
        rng = random.Random(seed * 100003 + attempt)
        chords = plan_harmony(bars, rng)
        rhythms = plan_rhythm(bars, rng)
        melody = _make_melody(key, chords, rhythms, chain, rng, rules)
        if melody is None:
            continue
        onsets = []
        times = []
        must_root = set()
        cad = cadence_bars(bars)
        for bar, root in enumerate(chords):
            beats = (0,) if bar == bars - 1 else (0, 2)
            for b in beats:
                t = bar * BEATS_PER_BAR + b
                if b == 0 and bar in cad:
                    must_root.add(len(onsets))
                onsets.append((root, sounding_at(melody, t), b == 0))
                times.append(t)
        line = generate_bass(key, onsets, rules, force_root=must_root)
        if line is None:
            continue
        bass = []
        for i, (t, p) in enumerate(zip(times, line)):
            dur = (times[i + 1] - t) if i + 1 < len(times) else BEATS_PER_BAR
            bass.append(Note(float(t), float(dur), p,
                             80 + PHRASE_ARCH[int(t // BEATS_PER_BAR) % 4] // 2))
        piece = Piece(key, chords, melody, bass, tempo, seed, order, attempt + 1)
        if not check_piece(piece, rules):
            return piece
    raise RuntimeError("could not compose a rule-abiding piece in %d attempts"
                       % max_attempts)
