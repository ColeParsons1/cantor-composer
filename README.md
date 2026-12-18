# Cantor

**Algorithmic composition with Markov melodies, voice-leading rules, and MIDI export.**

Cantor writes short two-voice pieces (a melody over a bass line) in any key
and mode, checks them against a set of machine-checkable voice-leading rules,
and saves them as real Type-0 Standard MIDI Files assembled byte by byte.
Everything is pure Python standard library, and every piece is reproducible
from its seed.

The melody comes from a second-order Markov chain trained on scale-step
intervals of a few public-domain tunes. It is shaped by a phrase-level
harmony plan (antecedent phrases end on a half cadence, consequent phrases on
an authentic cadence) and filtered by the same rules the checker enforces. A
Viterbi search then picks the smoothest bass line of chord tones that breaks
none of the rules against that melody.

## Features implemented

- **Music theory** (`cantor/theory.py`): keys in 7 modes (`major`, `minor`
  = harmonic minor, `aeolian`, `dorian`, `phrygian`, `lydian`, `mixolydian`),
  scale-degree <-> MIDI conversion, diatonic triads with Roman numerals and
  chord names, correct letter spelling (C# in D minor, E# in F# major), and
  MIDI key signatures.
- **Markov chains** (`cantor/markov.py`): first- or second-order, seeded,
  with back-off to shorter contexts and a weight hook so callers can veto or
  reshape candidates. Ships a small corpus (Ode to Joy, Twinkle, Frere Jacques,
  Amazing Grace, Lightly Row, scale figures).
- **Melody** (`cantor/melody.py`): 4-bar phrase harmony plans, 4/4 rhythm
  patterns (long notes at phrase ends, a whole-note final), chord tones on
  every downbeat, a stepwise approach to the final tonic, and
  `compose(tonic, mode, bars, seed, order, tempo)`.
- **Voice leading** (`cantor/voicelead.py`): a rule checker and a Viterbi bass
  generator. Rules:
  | rule | meaning |
  | --- | --- |
  | `range` | melody within C4-C6, bass within E2-D4 |
  | `max_leap` | melody leaps at most a major 6th, bass at most an octave |
  | `leap_resolution` | a melodic leap larger than a perfect 4th is followed by a step in the opposite direction |
  | `parallels` | no parallel perfect 5ths or octaves/unisons (compound intervals included) |
  | `crossing` | the bass never sounds above the melody |
- **MIDI** (`cantor/midi.py`): Type-0 SMF writer with VLQ delta times, track
  name, tempo, 4/4 time signature, key signature, program changes (flute
  melody, acoustic bass), and note on/off pairs, with note-offs ordered before
  note-ons at the same tick.
- **Reports** (`cantor/report.py`): a text summary on the terminal and an
  optional self-contained HTML page with an SVG piano roll, chord symbols, the
  rule-check verdict and a Web Audio **Play** button.
- **Committed samples**: `piece.mid` and `piece.html` (G major, seed 3,
  16 bars).

## Requirements

- Python 3.9 or newer (tested with 3.9.6)
- No third-party packages
- Any MIDI player or DAW to listen to `.mid` files (GarageBand, MuseScore,
  `timidity`), or a browser for the HTML report

## Usage

Run from the repository root.

```
$ python3 -m cantor --key G --mode major --seed 3 --bars 16 --out piece.mid --report piece.html
Cantor: G major, 16 bars, 96 bpm, seed 3, order-2 Markov (attempt 1)
progression: I IV I V IV ii V I I IV ii V I vi V I
chords:      G C G D C Am D G G C Am D G Em D G
  bar  1  I     G5 C6 C6 B5
  bar  2  IV    C6 B5 A5
  bar  3  I     G5 F#5 E5 D5 D5
  bar  4  V     F#5 A5 A5
  bar  5  IV    G5 B5 B5
  bar  6  ii    E5 F#5 G5 G5 E5 E5
  bar  7  V     D5 D5 C5
  bar  8  I     D5 E5 D5
  bar  9  I     B4 B4 C5 D5 C5
  bar 10  IV    C5 B4 B4 C5 D5
  bar 11  ii    C5 B4 A4 G4
  bar 12  V     F#4 D4 C4
  bar 13  I     D4 E4 F#4
  bar 14  vi    E4 D4 C4 C4 D4
  bar 15  V     D4 C4 E4 G4 F#4
  bar 16  I     G4
bass:        G3 B3 C4 C4 G3 B3 D4 A3 C4 C4 A3 C4 D4 F#3 G3 B3 G3 G3 C3 C3 A2 C3 D3 F#3 G3 G3 E3 E3 D3 F#3 G3
notes: 61 melody, 31 bass
voice leading: PASS (range, max leap, leap resolution, parallel 5ths/8ves, crossing)
wrote piece.mid (875 bytes, Type-0 MIDI, 480 ticks/quarter)
wrote piece.html
```

A minor-key piece with a first-order chain:

```
$ python3 -m cantor --key D --mode minor --seed 11 --bars 8 --order 1 --out dm.mid
Cantor: D minor, 8 bars, 96 bpm, seed 11, order-1 Markov (attempt 1)
progression: i iv ii° V VI ii° V i
chords:      Dm Gm Edim A Bb Edim A Dm
  bar  1  i     D5 A4
  bar  2  iv    D5 F5 D5
  bar  3  ii°   Bb4 D5 G5 G5
  bar  4  V     A5 G5 F5 E5
  bar  5  VI    D5 D5 Bb4 D5 Bb4
  bar  6  ii°   Bb4 A4 Bb4 G4 G4
  bar  7  V     A4 C#5
  bar  8  i     D5
bass:        D3 F3 G3 G3 E3 E3 A3 A3 Bb3 F3 E3 E3 A3 A3 D4
notes: 26 melody, 15 bass
voice leading: PASS (range, max leap, leap resolution, parallel 5ths/8ves, crossing)
wrote dm.mid (433 bytes, Type-0 MIDI, 480 ticks/quarter)
```

Options:

| flag | default | meaning |
| --- | --- | --- |
| `--key` | `C` | tonic (`G`, `F#`, `Bb`, ...) |
| `--mode` | `major` | `major`, `minor`, `aeolian`, `dorian`, `phrygian`, `lydian`, `mixolydian` |
| `--seed` | `0` | random seed; same seed = byte-identical MIDI |
| `--bars` | `16` | length in 4/4 bars |
| `--tempo` | `96` | beats per minute |
| `--order` | `2` | Markov order (1 or 2) |
| `--out` | `piece.mid` | MIDI output path |
| `--report` | none | also write the HTML report |
| `--quiet` | off | print only the file names |

The exit status is 0 when the piece passes every rule (it always should; the
composer retries with derived seeds until it does).

### Viewing the report in a browser

```
python3 -m http.server 8000
```

Then open http://localhost:8000/piece.html. The page shows the piano roll
(melody in orange, bass in blue, chord symbols above each bar), the
voice-leading verdict and a bar table. **Play** synthesises the piece with
Web Audio and moves a playhead across the roll; the MIDI file is linked at
the top.

### Running the tests

```
$ python3 -m unittest discover -s tests -v
...
Ran 42 tests in 0.244s

OK
```

The tests include an independent Standard MIDI File parser
(`tests/test_midi.py`) that reads the generated bytes back and checks the
header, track length, tempo, time and key signatures, program changes and
every note's pitch, start and duration. They check VLQ encoding against the
examples from the MIDI specification, confirm that seeded pieces in six
keys and modes pass the rule checker, plant each kind of violation (parallel
5ths, parallel octaves, unresolved leaps, range, max leap, crossing) and
confirm that it is caught, and check that a seed always gives the same MIDI
bytes.

## Library usage

```python
from cantor.melody import compose, check_piece
from cantor.midi import write_midi
from cantor.voicelead import check_lines

piece = compose("E", "dorian", bars=8, seed=42)
print([piece.key.roman(c) for c in piece.chords])
print(check_piece(piece))            # [] -> no violations
write_midi(piece, "dorian.mid")

# The checker works on any two aligned lines of MIDI pitches:
print(check_lines([67, 69], [60, 62]))
# [Violation(rule='parallels', index=1, message='parallel 5ths into onset 1')]
```

## How a piece is made

1. `plan_harmony` picks one chord per bar from phrase tables, for example
   `I IV ii V | I vi V I`. The last two bars are always V-I.
2. `plan_rhythm` assigns a rhythm pattern to each bar.
3. The melody walks the Markov chain over scale-step intervals. Each
   candidate note is weighted (chord tones favoured on beat 3, repeats and
   big leaps discouraged) and vetoed if it would break a rule, miss a
   downbeat chord tone, or spoil the final cadence.
4. `generate_bass` runs a Viterbi search over chord tones at beats 1 and 3
   of every bar. Leap size and non-root tones cost more, and parallel
   perfect intervals and voice crossing are forbidden.
5. `check_piece` re-checks the result. If any step fails, the next attempt
   seed is tried, so the output is deterministic for a given seed.

## Project layout

```
cantor/
  theory.py     keys, modes, degrees, triads, spelling
  markov.py     Markov chains + corpus
  melody.py     harmony plan, rhythm, melody, compose()
  voicelead.py  rule checker + bass generator
  midi.py       Type-0 MIDI writer
  report.py     text + HTML reports
  cli.py        command line
tests/          unittest suite (includes a MIDI parser)
piece.mid       sample output (G major, seed 3)
piece.html      sample report for piece.mid
```

## Roadmap

- Four-part SATB harmonisation with inner voices and doubling rules
- More rules: hidden 5ths/8ves into outer voices, consecutive leaps outlining
  dissonant intervals, tendency-tone resolution (leading tone to tonic)
- Secondary dominants and modulation to the dominant or relative key
- Learning the Markov model from user-supplied MIDI files
- Motif development (sequence, inversion, augmentation) across phrases
- Type-1 multi-track MIDI and a MusicXML exporter

## License

Released under the MIT License. See [LICENSE](LICENSE).
