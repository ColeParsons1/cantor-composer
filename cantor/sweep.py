"""Batch verification: compose and check every key x mode x seed in a grid.

``python3 -m cantor.sweep`` turns "every generated piece passes the rules"
from a sampled claim into a measured one. For each combination it composes
a piece, re-runs :func:`cantor.melody.check_piece` from scratch, and records
failures (composition errors or rule violations) and how many attempts the
composer needed.
"""

import argparse
import sys
import time
from collections import defaultdict

from .melody import check_piece, compose
from .theory import MODES

ALL_KEYS = ("C", "G", "D", "A", "E", "B", "F#", "C#",
            "F", "Bb", "Eb", "Ab", "Db", "Gb", "Cb")


class SweepResult(object):
    def __init__(self):
        self.pieces = 0
        self.failures = []          # (key, mode, seed, bars, reason)
        self.attempts = defaultdict(list)  # mode -> attempts per piece
        self.rule_counts = defaultdict(int)
        self.seconds = 0.0

    @property
    def passed(self):
        return self.pieces - len(self.failures)

    def all_attempts(self):
        return [a for v in self.attempts.values() for a in v]


def sweep(keys, modes, seeds, bar_counts, order=2, progress=None):
    """Compose and check every combination; returns a :class:`SweepResult`."""
    res = SweepResult()
    t0 = time.time()
    for bars in bar_counts:
        for mode in modes:
            for key in keys:
                for seed in seeds:
                    res.pieces += 1
                    try:
                        piece = compose(key, mode, bars, seed, order)
                    except (RuntimeError, ValueError) as exc:
                        res.failures.append((key, mode, seed, bars, str(exc)))
                        continue
                    res.attempts[mode].append(piece.attempts)
                    violations = check_piece(piece)
                    for v in violations:
                        res.rule_counts[v.rule] += 1
                    if violations:
                        res.failures.append((key, mode, seed, bars, "; ".join(
                            "%s: %s" % (v.rule, v.message) for v in violations)))
                    if progress:
                        progress(res)
    res.seconds = time.time() - t0
    return res


def parse_range(text):
    """``'0-4'`` -> [0..4], ``'1,3,7'`` -> [1, 3, 7], ``'2-3,9'`` -> [2, 3, 9]."""
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            lo, hi = part.split("-", 1) if not part.startswith("-") else (part, part)
            lo, hi = int(lo), int(hi)
            if hi < lo:
                raise ValueError("empty range %r" % part)
            out.extend(range(lo, hi + 1))
        else:
            out.append(int(part))
    if not out:
        raise ValueError("no values in %r" % text)
    return out


def format_report(res, keys, modes, seeds, bar_counts):
    att = res.all_attempts()
    lines = ["swept %d pieces: %d keys x %d modes x %d seeds x bars %s"
             % (res.pieces, len(keys), len(modes), len(seeds),
                ",".join(str(b) for b in bar_counts)),
             "passed %d / %d (%.1f%%) in %.1f s"
             % (res.passed, res.pieces, 100.0 * res.passed / max(1, res.pieces),
                res.seconds)]
    if att:
        lines.append("composer attempts: mean %.2f, max %d" % (sum(att) / float(len(att)),
                                                              max(att)))
        for mode in modes:
            a = res.attempts.get(mode)
            if a:
                lines.append("  %-10s mean %.2f  max %d" % (mode, sum(a) / float(len(a)),
                                                           max(a)))
    for key, mode, seed, bars, reason in res.failures[:20]:
        lines.append("FAIL %s %s seed %d bars %d: %s" % (key, mode, seed, bars, reason))
    if len(res.failures) > 20:
        lines.append("... %d more failures" % (len(res.failures) - 20))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="python3 -m cantor.sweep",
        description="Compose and rule-check every key/mode/seed combination.")
    ap.add_argument("--keys", default="all",
                    help="comma-separated tonics or 'all' (15 spelled keys)")
    ap.add_argument("--modes", default="all",
                    help="comma-separated modes or 'all'")
    ap.add_argument("--seeds", default="0-4", help="e.g. 0-9 or 1,5,7")
    ap.add_argument("--bars", default="8,16", help="comma-separated bar counts")
    ap.add_argument("--order", type=int, choices=(1, 2), default=2)
    args = ap.parse_args(argv)
    keys = ALL_KEYS if args.keys == "all" else [k.strip() for k in args.keys.split(",")]
    modes = sorted(MODES) if args.modes == "all" else [m.strip() for m in args.modes.split(",")]
    bad = [m for m in modes if m not in MODES]
    if bad:
        print("error: unknown mode %r" % bad[0], file=sys.stderr)
        return 2
    try:
        seeds = parse_range(args.seeds)
        bar_counts = parse_range(args.bars)
    except ValueError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if any(not 1 <= b <= 512 for b in bar_counts):
        print("error: bar counts must be within 1-512", file=sys.stderr)
        return 2
    res = sweep(keys, modes, seeds, bar_counts, args.order)
    print(format_report(res, keys, modes, seeds, bar_counts))
    return 1 if res.failures else 0


if __name__ == "__main__":
    sys.exit(main())
