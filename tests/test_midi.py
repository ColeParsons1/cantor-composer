"""MIDI output is verified with an independent mini-parser written here."""

import os
import shutil
import struct
import tempfile
import unittest

from cantor.melody import compose
from cantor.midi import decode_vlq, encode_vlq, midi_bytes, piece_to_midi, write_midi
from cantor.theory import Note


def read_vlq(data, pos):
    value = 0
    for _ in range(4):
        b = data[pos]
        pos += 1
        value = (value << 7) | (b & 0x7F)
        if b < 0x80:
            return value, pos
    raise ValueError("VLQ longer than 4 bytes")


def parse_smf(data):
    """Minimal Standard MIDI File parser (no running status needed)."""
    assert data[:4] == b"MThd", "missing MThd"
    hlen, fmt, ntrks, division = struct.unpack(">IHHH", data[4:14])
    assert hlen == 6
    pos = 8 + hlen
    tracks = []
    for _ in range(ntrks):
        assert data[pos:pos + 4] == b"MTrk", "missing MTrk"
        (tlen,) = struct.unpack(">I", data[pos + 4:pos + 8])
        end = pos + 8 + tlen
        p = pos + 8
        tick = 0
        events = []
        while p < end:
            delta, p = read_vlq(data, p)
            tick += delta
            status = data[p]
            if status == 0xFF:
                kind = data[p + 1]
                length, q = read_vlq(data, p + 2)
                events.append((tick, "meta", kind, data[q:q + length]))
                p = q + length
            else:
                hi = status & 0xF0
                ch = status & 0x0F
                if hi in (0x80, 0x90):
                    events.append((tick, "off" if hi == 0x80 or data[p + 2] == 0 else "on",
                                   ch, data[p + 1], data[p + 2]))
                    p += 3
                elif hi == 0xC0:
                    events.append((tick, "program", ch, data[p + 1]))
                    p += 2
                else:
                    raise ValueError("unexpected status %02x" % status)
        assert p == end, "track length mismatch"
        tracks.append(events)
        pos = end
    assert pos == len(data), "trailing bytes"
    return {"format": fmt, "division": division, "tracks": tracks}


def notes_from_events(events, division):
    """Pair note-on/off into (channel, pitch, start_beats, dur_beats)."""
    open_notes = {}
    out = []
    for ev in events:
        if ev[1] == "on":
            open_notes[(ev[2], ev[3])] = ev[0]
        elif ev[1] == "off":
            start = open_notes.pop((ev[2], ev[3]))
            out.append((ev[2], ev[3], start / division, (ev[0] - start) / division))
    assert not open_notes, "hanging notes"
    return sorted(out, key=lambda n: (n[0], n[2]))


class VLQTests(unittest.TestCase):
    CASES = [(0, b"\x00"), (0x40, b"\x40"), (0x7F, b"\x7f"), (0x80, b"\x81\x00"),
             (0x2000, b"\xc0\x00"), (0x3FFF, b"\xff\x7f"), (0x4000, b"\x81\x80\x00"),
             (0x1FFFFF, b"\xff\xff\x7f"), (0x200000, b"\x81\x80\x80\x00"),
             (0x0FFFFFFF, b"\xff\xff\xff\x7f")]

    def test_spec_examples(self):
        for value, enc in self.CASES:
            self.assertEqual(encode_vlq(value), enc, hex(value))
            self.assertEqual(decode_vlq(enc), (value, len(enc)))
            self.assertEqual(read_vlq(enc, 0), (value, len(enc)))

    def test_out_of_range(self):
        with self.assertRaises(ValueError):
            encode_vlq(-1)
        with self.assertRaises(ValueError):
            encode_vlq(0x10000000)


class MidiFileTests(unittest.TestCase):
    def test_simple_file_round_trip(self):
        notes = [Note(0.0, 1.0, 60, 100), Note(1.0, 0.5, 62, 90), Note(1.5, 2.5, 64, 80)]
        data = midi_bytes({0: notes}, tempo_bpm=100, key_signature=(-1, 0))
        smf = parse_smf(data)
        self.assertEqual(smf["format"], 0)
        self.assertEqual(len(smf["tracks"]), 1)
        self.assertEqual(smf["division"], 480)
        events = smf["tracks"][0]
        metas = {e[2]: e[3] for e in events if e[1] == "meta"}
        self.assertEqual(struct.unpack(">I", b"\x00" + metas[0x51])[0], 600000)
        self.assertEqual(metas[0x58][:2], bytes([4, 2]))
        self.assertEqual(struct.unpack(">bB", metas[0x59]), (-1, 0))
        self.assertEqual(events[-1][1:3], ("meta", 0x2F))
        parsed = notes_from_events(events, smf["division"])
        self.assertEqual([(p, s, d) for _, p, s, d in parsed],
                         [(60, 0.0, 1.0), (62, 1.0, 0.5), (64, 1.5, 2.5)])

    def test_repeated_pitch_off_before_on(self):
        notes = [Note(0.0, 1.0, 60, 100), Note(1.0, 1.0, 60, 100)]
        events = parse_smf(midi_bytes({0: notes}))["tracks"][0]
        at_480 = [e[1] for e in events if e[0] == 480 and e[1] in ("on", "off")]
        self.assertEqual(at_480, ["off", "on"])

    def test_composed_piece_parses_back_exactly(self):
        piece = compose("G", "major", 16, 3)
        smf = parse_smf(piece_to_midi(piece))
        events = smf["tracks"][0]
        progs = {e[2]: e[3] for e in events if e[1] == "program"}
        self.assertEqual(progs, {0: 73, 1: 32})
        parsed = notes_from_events(events, smf["division"])
        mel = [(p, s, d) for ch, p, s, d in parsed if ch == 0]
        bass = [(p, s, d) for ch, p, s, d in parsed if ch == 1]
        self.assertEqual(mel, [(n.pitch, n.start, n.dur) for n in piece.melody])
        self.assertEqual(bass, [(n.pitch, n.start, n.dur) for n in piece.bass])
        last_tick = max(e[0] for e in events)
        self.assertEqual(last_tick, piece.total_beats * 480)
        sf, mi = struct.unpack(">bB", [e[3] for e in events
                                       if e[1] == "meta" and e[2] == 0x59][0])
        self.assertEqual((sf, mi), (1, 0))  # G major: one sharp

    def test_type1_file_has_conductor_and_voice_tracks(self):
        piece = compose("Eb", "dorian", 8, 4)
        smf = parse_smf(piece_to_midi(piece, midi_format=1))
        self.assertEqual(smf["format"], 1)
        self.assertEqual(len(smf["tracks"]), 3)
        conductor, mel_t, bass_t = smf["tracks"]
        metas = lambda t: [e[2] for e in t if e[1] == "meta"]
        # Tempo, time and key signature live only in the conductor track.
        self.assertIn(0x51, metas(conductor))
        self.assertIn(0x59, metas(conductor))
        self.assertFalse([e for e in conductor if e[1] in ("on", "off")])
        for t in (mel_t, bass_t):
            self.assertNotIn(0x51, metas(t))
        names = [e[3] for t in (mel_t, bass_t) for e in t
                 if e[1] == "meta" and e[2] == 0x03]
        self.assertEqual(names, [b"Melody", b"Bass"])
        mel = notes_from_events(mel_t, smf["division"])
        bass = notes_from_events(bass_t, smf["division"])
        self.assertEqual([(p, st, d) for _, p, st, d in mel],
                         [(n.pitch, n.start, n.dur) for n in piece.melody])
        self.assertEqual([(p, st, d) for _, p, st, d in bass],
                         [(n.pitch, n.start, n.dur) for n in piece.bass])
        self.assertEqual({e[2] for e in bass_t if e[1] == "on"}, {1})
        with self.assertRaises(ValueError):
            piece_to_midi(piece, midi_format=2)

    def test_type0_output_is_unchanged_by_default(self):
        piece = compose("G", "major", 16, 3)
        self.assertEqual(piece_to_midi(piece), piece_to_midi(piece, midi_format=0))

    def test_write_midi_to_disk(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, "x.mid")
            piece = compose("D", "minor", 8, 1)
            n = write_midi(piece, path)
            with open(path, "rb") as fh:
                data = fh.read()
            self.assertEqual(len(data), n)
            self.assertEqual(parse_smf(data)["format"], 0)
        finally:
            shutil.rmtree(tmp)

    def test_rejects_tempos_that_do_not_fit_24_bits(self):
        note = [Note(0.0, 1.0, 60, 90)]
        for bpm in (0, -10, 1, 3.5, float("nan"), True):
            with self.assertRaises(ValueError, msg=repr(bpm)):
                midi_bytes({0: note}, tempo_bpm=bpm)
        # 3.58 bpm is the slowest tempo a 24-bit microsecond count can hold.
        data = midi_bytes({0: note}, tempo_bpm=3.58)
        meta = [e for e in parse_smf(data)["tracks"][0] if e[1] == "meta" and e[2] == 0x51][0]
        self.assertEqual(int.from_bytes(meta[3], "big"), int(round(60000000 / 3.58)))

    def test_rejects_bad_notes(self):
        with self.assertRaises(ValueError):
            midi_bytes({0: [Note(0.0, 0.0, 60, 100)]})
        with self.assertRaises(ValueError):
            midi_bytes({0: [Note(0.0, 1.0, 128, 100)]})


if __name__ == "__main__":
    unittest.main()
