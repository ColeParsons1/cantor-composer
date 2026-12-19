"""Command-line interface: ``python3 -m cantor --key G --mode major ...``."""

import argparse
import os
import struct
import sys

from .melody import check_piece, check_voices, compose
from .export import write_json
from .midi import melody_from_midi, read_midi, write_midi
from .musicxml import write_musicxml
from .report import text_report, write_html
from .theory import MODES, Key, Note


MIN_TEMPO, MAX_TEMPO = 20, 400
MAX_BARS = 512


def _int_in(lo, hi, what):
    def parse(text):
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError("%r is not an integer" % text)
        if not lo <= value <= hi:
            raise argparse.ArgumentTypeError("%s must be within %d-%d, got %d"
                                             % (what, lo, hi, value))
        return value
    return parse


def build_parser():
    ap = argparse.ArgumentParser(
        prog="python3 -m cantor",
        description="Compose a two-voice piece (Markov melody + rule-checked "
                    "bass) and export it as a Type-0 MIDI file.")
    ap.add_argument("--key", default="C", help="tonic, e.g. G, F#, Bb (default C)")
    ap.add_argument("--mode", default="major", choices=sorted(MODES))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--bars", type=_int_in(1, MAX_BARS, "bars"), default=16,
                    help="length in 4/4 bars, 1-%d (default 16)" % MAX_BARS)
    ap.add_argument("--tempo", type=_int_in(MIN_TEMPO, MAX_TEMPO, "tempo"),
                    default=96, help="beats per minute, %d-%d (default 96)"
                    % (MIN_TEMPO, MAX_TEMPO))
    ap.add_argument("--order", type=int, default=2, choices=(1, 2),
                    help="Markov order for the melody (default 2)")
    ap.add_argument("--out", default="piece.mid", help="MIDI output path")
    ap.add_argument("--report", default=None,
                    help="also write an HTML report (piano roll + player)")
    ap.add_argument("--train", nargs="+", default=[], metavar="MIDI",
                    help="also learn melodic motion from these MIDI files")
    ap.add_argument("--midi-format", type=int, choices=(0, 1), default=0,
                    help="0 = single track (default), 1 = conductor + one track per voice")
    ap.add_argument("--musicxml", default=None,
                    help="also write a MusicXML score (.musicxml)")
    ap.add_argument("--json", default=None,
                    help="also write the piece (chords, notes, verdict) as JSON")
    ap.add_argument("--check", default=None, metavar="MIDI",
                    help="check an existing two-voice MIDI file against the "
                         "rules (in --key/--mode) instead of composing")
    ap.add_argument("--title", default=None,
                    help="title for the MIDI track name, MusicXML score and HTML report")
    ap.add_argument("--quiet", action="store_true", help="only print file names")
    return ap


def cmd_check(args):
    """Check the top and bottom voices of an existing MIDI file."""
    try:
        with open(args.check, "rb") as fh:
            _, raw = read_midi(fh.read())
        key = Key(args.key, args.mode)
    except (OSError, ValueError, IndexError, struct.error) as exc:
        print("error: cannot check %s: %s" % (args.check, exc), file=sys.stderr)
        return 2
    groups = {}
    for track, ch, pitch, start, dur, vel in raw:
        groups.setdefault((track, ch), []).append(Note(start, dur, pitch, vel))
    if len(groups) < 2:
        print("error: %s needs two voices (tracks or channels), found %d"
              % (args.check, len(groups)), file=sys.stderr)
        return 2
    mean = lambda g: sum(n.pitch for n in g) / float(len(g))
    ordered = sorted(groups.values(), key=mean)
    bass, melody = ordered[0], ordered[-1]
    violations = check_voices(key, melody, bass)
    print("checked %s as %s: %d melody notes, %d bass notes"
          % (args.check, key.name, len(melody), len(bass)))
    if violations:
        print("voice leading: %d violation(s)" % len(violations))
        for v in violations:
            print("  [%s] %s" % (v.rule, v.message))
        return 1
    print("voice leading: PASS")
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.check:
        return cmd_check(args)
    training = []
    for path in args.train:
        try:
            with open(path, "rb") as fh:
                line = melody_from_midi(fh.read())
        except (OSError, ValueError, IndexError, struct.error) as exc:
            print("error: cannot read %s: %s" % (path, exc), file=sys.stderr)
            return 2
        if len(line) < 3:
            print("error: %s has too few notes to learn from" % path, file=sys.stderr)
            return 2
        training.append(line)
        if not args.quiet:
            print("trained on %s: %d melody notes" % (path, len(line)))
    try:
        piece = compose(args.key, args.mode, args.bars, args.seed, args.order,
                        args.tempo, training=training)
    except (ValueError, RuntimeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    piece.title = args.title
    violations = check_piece(piece)
    size = write_midi(piece, args.out, midi_format=args.midi_format)
    if not args.quiet:
        print(text_report(piece, violations))
    print("wrote %s (%d bytes, Type-%d MIDI, 480 ticks/quarter)"
          % (args.out, size, args.midi_format))
    if args.musicxml:
        size = write_musicxml(piece, args.musicxml)
        print("wrote %s (%d bytes, MusicXML 3.1, 2 staves)" % (args.musicxml, size))
    if args.json:
        size = write_json(piece, args.json, violations)
        print("wrote %s (%d bytes, JSON)" % (args.json, size))
    if args.report:
        write_html(piece, args.report, os.path.relpath(
            args.out, os.path.dirname(os.path.abspath(args.report)) or "."))
        print("wrote %s" % args.report)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
