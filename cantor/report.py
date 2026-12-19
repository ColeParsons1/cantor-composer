"""Text and HTML reports for a composed piece.

The HTML report is a single self-contained file: an SVG piano roll (melody
and bass, chord symbols per bar), the rule-check results, and a small Web
Audio player that plays the embedded note list in the browser.
"""

import html
import json

from .melody import BEATS_PER_BAR, check_piece, phrase_ends
from .theory import midi_to_name


def text_report(piece, violations=None):
    if violations is None:
        violations = check_piece(piece)
    k = piece.key
    lines = [
        "Cantor: %s, %d bars, %d bpm, seed %d, order-%d Markov (attempt %d)"
        % (k.name, piece.bars, piece.tempo, piece.seed, piece.order, piece.attempts),
        "progression: " + " ".join(k.roman(c) for c in piece.chords),
        "chords:      " + " ".join(k.chord_name(c) for c in piece.chords),
    ]
    for i, bar in enumerate(piece.bar_strings()):
        lines.append("  bar %2d  %-5s %s" % (i + 1, k.roman(piece.chords[i]), bar))
    lines.append("bass:        " + " ".join(k.spell(p) for p in piece.bass_line()))
    lines.append("notes: %d melody, %d bass" % (len(piece.melody), len(piece.bass)))
    if violations:
        lines.append("voice leading: %d violation(s)" % len(violations))
        for v in violations:
            lines.append("  [%s] %s" % (v.rule, v.message))
    else:
        lines.append("voice leading: PASS (range, max leap, leap resolution, "
                     "dissonant outlines, parallel 5ths/8ves, hidden 5ths/8ves, "
                     "crossing, leading tone, augmented 2nds, cadences)")
    return "\n".join(lines)


_CSS = """
body{margin:0;background:#14161c;color:#dde3ee;font:14px/1.5 -apple-system,Segoe UI,Helvetica,Arial,sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px}
h1{font-size:22px;margin:0 0 4px} .sub{color:#8d97a8;margin:0 0 16px}
.card{background:#1c1f27;border:1px solid #2a2f3a;border-radius:10px;padding:16px;margin:16px 0}
button{background:#3a7bd5;color:#fff;border:0;border-radius:6px;padding:8px 16px;font-size:14px;cursor:pointer}
button:disabled{opacity:.5} .legend span{display:inline-block;margin-right:16px}
.sw{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.pass{color:#5fd38d;font-weight:600} .fail{color:#ff6b6b;font-weight:600}
table{border-collapse:collapse;width:100%} td,th{padding:4px 8px;border-bottom:1px solid #2a2f3a;text-align:left}
.svgwrap{overflow-x:auto} code{color:#ffd479}
"""

_JS = """
const DATA = JSON.parse(document.getElementById('piece-data').textContent);
let ctx = null, playing = false, timer = null;
const btn = document.getElementById('play'), cursor = document.getElementById('cursor');
function mtof(m){return 440*Math.pow(2,(m-69)/12);}
function tone(t0, n, type, gain){
  const o = ctx.createOscillator(), g = ctx.createGain();
  o.type = type; o.frequency.value = mtof(n.pitch);
  const spb = 60/DATA.tempo, s = t0 + n.start*spb, e = s + n.dur*spb*0.95;
  const v = gain*n.velocity/127;
  g.gain.setValueAtTime(0, s); g.gain.linearRampToValueAtTime(v, s+0.02);
  g.gain.setTargetAtTime(v*0.6, s+0.05, 0.2); g.gain.linearRampToValueAtTime(0, e);
  o.connect(g).connect(ctx.destination); o.start(s); o.stop(e+0.05);
}
document.addEventListener('keydown', e => {
  if (e.code === 'Space' && e.target === document.body) { e.preventDefault(); btn.onclick(); }
});
btn.onclick = () => {
  if (playing) { ctx.close(); ctx = null; playing = false; btn.textContent = 'Play'; clearInterval(timer); cursor.setAttribute('x', -10); return; }
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  const t0 = ctx.currentTime + 0.1;
  DATA.melody.forEach(n => tone(t0, n, 'triangle', 0.35));
  DATA.bass.forEach(n => tone(t0, n, 'sine', 0.45));
  playing = true; btn.textContent = 'Stop';
  const total = DATA.beats*60/DATA.tempo;
  timer = setInterval(() => {
    if (!ctx) return;
    const t = ctx.currentTime - t0;
    if (t > total + 0.5) { btn.onclick(); return; }
    cursor.setAttribute('x', DATA.x0 + Math.max(0, t)*DATA.tempo/60*DATA.pxPerBeat);
  }, 30);
};
"""


def cadence_labels(piece):
    """``{bar_index: 'HC' | 'PAC'}`` for every phrase ending.

    HC = half cadence (antecedent ends on V); PAC = perfect authentic
    cadence (V-I in root position with the melody on the tonic); a
    consequent whose melody ends elsewhere is an IAC (imperfect).
    """
    out = {}
    for end, kind in phrase_ends(piece.bars):
        if kind == "antecedent":
            out[end] = "HC"
        else:
            last = [n for n in piece.melody if n.start < (end + 1) * BEATS_PER_BAR][-1]
            out[end] = "PAC" if last.pitch % 12 == piece.key.tonic_pc else "IAC"
    return out


def _piano_roll(piece, px_per_beat=28, px_per_semi=7):
    notes = piece.melody + piece.bass
    lo = min(n.pitch for n in notes) - 2
    hi = max(n.pitch for n in notes) + 2
    x0, y0 = 44, 24
    width = x0 + piece.total_beats * px_per_beat + 10
    height = y0 + (hi - lo + 1) * px_per_semi + 26  # room for cadence labels
    flats = piece.key.uses_flats

    def y(p):
        return y0 + (hi - p) * px_per_semi

    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
             'viewBox="0 0 %d %d" role="img" aria-label="piano roll">'
             % (width, height, width, height)]
    parts.append('<rect width="100%" height="100%" fill="#101218"/>')
    for p in range(lo, hi + 1):
        if p % 12 in (1, 3, 6, 8, 10):
            parts.append('<rect x="%d" y="%d" width="%d" height="%d" fill="#161922"/>'
                         % (x0, y(p), width - x0, px_per_semi))
        if p % 12 == 0:
            parts.append('<text x="4" y="%d" fill="#6d7686" font-size="10">%s</text>'
                         % (y(p) + px_per_semi, midi_to_name(p, flats)))
            parts.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="#262b36"/>'
                         % (x0, width, y(p) + px_per_semi, y(p) + px_per_semi))
    for b in range(piece.bars + 1):
        x = x0 + b * BEATS_PER_BAR * px_per_beat
        parts.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="#3a4150"/>'
                     % (x, x, y0 - 4, height - 6))
        if b < piece.bars:
            r = piece.chords[b]
            parts.append('<text x="%d" y="14" fill="#c9d1e0" font-size="11">%s '
                         '<tspan fill="#7f8899">%s</tspan></text>'
                         % (x + 4, html.escape(piece.key.roman(r)),
                            html.escape(piece.key.chord_name(r))))
    for bar, label in cadence_labels(piece).items():
        x = x0 + (bar + 1) * BEATS_PER_BAR * px_per_beat - 4
        parts.append('<text x="%d" y="%d" fill="#ffd479" font-size="11" '
                     'text-anchor="end" class="cadence">%s</text>'
                     % (x, height - 4, label))
    for n, color in [(n, "#ffb454") for n in piece.melody] + \
                    [(n, "#4fb3ff") for n in piece.bass]:
        parts.append('<rect x="%.1f" y="%d" width="%.1f" height="%d" rx="2" '
                     'fill="%s"><title>%s beat %.1f</title></rect>'
                     % (x0 + n.start * px_per_beat + 1, y(n.pitch),
                        n.dur * px_per_beat - 2, px_per_semi - 1, color,
                        piece.key.spell(n.pitch), n.start + 1))
    parts.append('<rect id="cursor" x="-10" y="%d" width="2" height="%d" fill="#ff5c8a"/>'
                 % (y0 - 4, height - y0))
    parts.append("</svg>")
    return "".join(parts), x0


def html_report(piece, midi_name="piece.mid", violations=None,
                px_per_beat=28):
    if violations is None:
        violations = check_piece(piece)
    k = piece.key
    svg, x0 = _piano_roll(piece, px_per_beat)
    data = {
        "tempo": piece.tempo, "beats": piece.total_beats,
        "x0": x0, "pxPerBeat": px_per_beat,
        "melody": [n._asdict() for n in piece.melody],
        "bass": [n._asdict() for n in piece.bass],
    }
    if violations:
        verdict = '<span class="fail">%d violation(s)</span><ul>%s</ul>' % (
            len(violations), "".join("<li><code>%s</code> %s</li>" % (
                html.escape(v.rule), html.escape(v.message)) for v in violations))
    else:
        verdict = '<span class="pass">PASS</span> &mdash; 0 violations'
    rules_rows = "".join("<tr><td><code>%s</code></td><td>%s</td></tr>" % r for r in [
        ("range", "melody within C4&ndash;C6, bass within E2&ndash;D4"),
        ("max_leap", "melody leaps &le; major 6th, bass leaps &le; octave"),
        ("leap_resolution", "melodic leap &gt; perfect 4th resolves by contrary step"),
        ("outline", "two same-direction leaps never span a tritone, a 7th or more than an octave"),
        ("parallels", "no parallel perfect 5ths or octaves between melody and bass"),
        ("hidden", "no hidden 5ths/octaves: similar motion into a perfect interval with a melodic leap"),
        ("crossing", "bass never above the melody, even under a held bass note"),
        ("leading_tone", "the leading tone rises to the tonic unless the line descends by step"),
        ("augmented_2nd", "no melodic augmented 2nd (b6&ndash;#7 in harmonic minor)"),
        ("cadence", "antecedents end on root-position V, consequents on root-position V&ndash;I, melody ends on the tonic"),
    ])
    cads = cadence_labels(piece)
    bars = "".join("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        i + 1, html.escape(k.roman(piece.chords[i])),
        html.escape(k.chord_name(piece.chords[i])), html.escape(s), cads.get(i, ""))
        for i, s in enumerate(piece.bar_strings()))
    title = "Cantor &mdash; %s, seed %d" % (html.escape(k.name), piece.seed)
    title_plain = "Cantor - %s, seed %d" % (k.name, piece.seed)
    if piece.title:
        title, title_plain = html.escape(piece.title), piece.title
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title_plain)s</title><style>%(css)s</style></head>
<body><main>
<h1>%(title)s</h1>
<p class="sub">%(bars)d bars of 4/4 at %(tempo)d bpm &middot; order-%(order)d Markov melody &middot;
MIDI file: <a href="%(midi)s" style="color:#7fb6ff">%(midi)s</a></p>
<div class="card"><button id="play">Play</button>
<span class="legend" style="margin-left:16px"><span><i class="sw" style="background:#ffb454"></i>melody</span>
<span><i class="sw" style="background:#4fb3ff"></i>bass</span>
<span><i class="sw" style="background:#ff5c8a"></i>playhead</span></span>
<div class="svgwrap" style="margin-top:12px">%(svg)s</div></div>
<div class="card"><h3 style="margin-top:0">Voice-leading check: %(verdict)s</h3>
<table>%(rules)s</table></div>
<div class="card"><h3 style="margin-top:0">Bars</h3>
<table><tr><th>bar</th><th>function</th><th>chord</th><th>melody</th><th>cadence</th></tr>%(rows)s</table>
<p class="sub" style="margin:8px 0 0">HC = half cadence, PAC = perfect authentic cadence, IAC = imperfect authentic cadence. Press <code>Space</code> to play or stop.</p></div>
</main>
<script type="application/json" id="piece-data">%(data)s</script>
<script>%(js)s</script>
</body></html>
""" % {"title": title, "title_plain": html.escape(title_plain),
       "css": _CSS, "bars": piece.bars, "tempo": piece.tempo, "order": piece.order,
       "midi": html.escape(midi_name), "svg": svg, "verdict": verdict,
       "rules": rules_rows, "rows": bars,
       "data": json.dumps(data, separators=(",", ":")).replace("</", "<\\/"),
       "js": _JS}


def write_html(piece, path, midi_name="piece.mid"):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html_report(piece, midi_name))
