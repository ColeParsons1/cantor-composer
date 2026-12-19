"""JSON export of a composed piece, for other tools and notebooks."""

import json

from .melody import check_piece


def piece_to_dict(piece, violations=None):
    """Plain-data description of ``piece`` (key, chords, notes, verdict)."""
    if violations is None:
        violations = check_piece(piece)
    k = piece.key
    sf, mi = k.key_signature()

    def notes(seq):
        return [{"start": n.start, "dur": n.dur, "pitch": n.pitch,
                 "name": k.spell(n.pitch), "velocity": n.velocity} for n in seq]

    return {
        "title": piece.title,
        "key": {"tonic": k.tonic_name, "mode": k.mode, "signature": sf,
                "minor": bool(mi)},
        "bars": piece.bars,
        "tempo": piece.tempo,
        "seed": piece.seed,
        "order": piece.order,
        "attempts": piece.attempts,
        "chords": [{"bar": i + 1, "degree": c, "roman": k.roman(c),
                    "name": k.chord_name(c)} for i, c in enumerate(piece.chords)],
        "melody": notes(piece.melody),
        "bass": notes(piece.bass),
        "violations": [{"rule": v.rule, "index": v.index, "message": v.message}
                       for v in violations],
        "passed": not violations,
    }


def write_json(piece, path, violations=None):
    text = json.dumps(piece_to_dict(piece, violations), indent=2,
                      ensure_ascii=False) + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return len(text.encode("utf-8"))
