"""Command-line interface: ``python3 -m cantor --key G --mode major ...``."""

import argparse
import os
import sys

from .melody import check_piece, compose
from .midi import write_midi
from .report import text_report, write_html
from .theory import MODES


def build_parser():
    ap = argparse.ArgumentParser(
        prog="python3 -m cantor",
        description="Compose a two-voice piece (Markov melody + rule-checked "
                    "bass) and export it as a Type-0 MIDI file.")
    ap.add_argument("--key", default="C", help="tonic, e.g. G, F#, Bb (default C)")
    ap.add_argument("--mode", default="major", choices=sorted(MODES))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--bars", type=int, default=16)
    ap.add_argument("--tempo", type=int, default=96, help="beats per minute")
    ap.add_argument("--order", type=int, default=2, choices=(1, 2),
                    help="Markov order for the melody (default 2)")
    ap.add_argument("--out", default="piece.mid", help="MIDI output path")
    ap.add_argument("--report", default=None,
                    help="also write an HTML report (piano roll + player)")
    ap.add_argument("--quiet", action="store_true", help="only print file names")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.bars < 1:
        print("error: --bars must be >= 1", file=sys.stderr)
        return 2
    try:
        piece = compose(args.key, args.mode, args.bars, args.seed, args.order,
                        args.tempo)
    except (ValueError, RuntimeError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    violations = check_piece(piece)
    size = write_midi(piece, args.out)
    if not args.quiet:
        print(text_report(piece, violations))
    print("wrote %s (%d bytes, Type-0 MIDI, 480 ticks/quarter)" % (args.out, size))
    if args.report:
        write_html(piece, args.report, os.path.relpath(
            args.out, os.path.dirname(os.path.abspath(args.report)) or "."))
        print("wrote %s" % args.report)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
