"""Standard MIDI File writer (Type 0, single track), from raw bytes.

Layout written by :func:`piece_to_midi`::

    MThd  len=6  format=0  ntrks=1  division=480 ticks/quarter
    MTrk  len=N
          delta FF 03 <name>             track name
          delta FF 51 03 tttttt          tempo (microseconds per quarter)
          delta FF 58 04 04 02 18 08     time signature 4/4
          delta FF 59 02 sf mi           key signature
          delta Cn pp                    program change per channel
          delta 9n kk vv / 8n kk 40      note on / note off
          delta FF 2F 00                 end of track

Delta times are variable-length quantities (VLQ): 7 bits per byte, most
significant group first, high bit set on every byte except the last.
"""

import struct

TICKS_PER_QUARTER = 480
MELODY_CHANNEL = 0
BASS_CHANNEL = 1
MELODY_PROGRAM = 73   # General MIDI flute (0-based)
BASS_PROGRAM = 32     # acoustic bass


def encode_vlq(value):
    """Encode a non-negative integer as a MIDI variable-length quantity."""
    if value < 0 or value > 0x0FFFFFFF:
        raise ValueError("VLQ value out of range: %r" % value)
    out = [value & 0x7F]
    value >>= 7
    while value:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(out))


def decode_vlq(data, pos=0):
    """Decode a VLQ at ``data[pos]``; returns ``(value, next_pos)``."""
    value = 0
    while True:
        b = data[pos]
        pos += 1
        value = (value << 7) | (b & 0x7F)
        if not b & 0x80:
            return value, pos


def _meta(kind, payload):
    return bytes([0xFF, kind]) + encode_vlq(len(payload)) + payload


def track_events(notes_by_channel, tempo_bpm=120, key_signature=(0, 0),
                 name="Cantor", programs=None, tpq=TICKS_PER_QUARTER):
    """Build the absolute-time event list ``[(tick, order, bytes), ...]``.

    ``notes_by_channel`` maps channel -> iterable of notes with ``start``,
    ``dur`` (beats), ``pitch`` and ``velocity``. At equal ticks note-offs sort
    before note-ons so repeated pitches retrigger cleanly.
    """
    events = []
    events.append((0, 0, _meta(0x03, name.encode("ascii", "replace"))))
    if isinstance(tempo_bpm, bool) or not isinstance(tempo_bpm, (int, float)) \
            or not tempo_bpm > 0:
        raise ValueError("tempo must be a positive number of bpm, got %r"
                         % (tempo_bpm,))
    usec = int(round(60000000.0 / tempo_bpm))
    # The tempo meta event holds 24 bits: 1..16777215 microseconds/quarter,
    # i.e. roughly 3.6 to 60 million bpm.
    if not 1 <= usec <= 0xFFFFFF:
        raise ValueError("tempo %r bpm does not fit a MIDI tempo event" % (tempo_bpm,))
    events.append((0, 0, _meta(0x51, struct.pack(">I", usec)[1:])))
    events.append((0, 0, _meta(0x58, bytes([4, 2, 24, 8]))))
    sf, mi = key_signature
    events.append((0, 0, _meta(0x59, struct.pack(">bB", sf, mi))))
    for ch, prog in sorted((programs or {}).items()):
        events.append((0, 1, bytes([0xC0 | ch, prog & 0x7F])))
    for ch, notes in sorted(notes_by_channel.items()):
        for n in notes:
            on = int(round(n.start * tpq))
            off = int(round((n.start + n.dur) * tpq))
            if off <= on:
                raise ValueError("note with non-positive duration: %r" % (n,))
            if not 0 <= n.pitch <= 127:
                raise ValueError("pitch out of MIDI range: %r" % (n,))
            events.append((on, 3, bytes([0x90 | ch, n.pitch, max(1, min(127, n.velocity))])))
            events.append((off, 2, bytes([0x80 | ch, n.pitch, 64])))
    events.sort(key=lambda e: (e[0], e[1]))
    return events


def write_track(events):
    body = bytearray()
    last = 0
    for tick, _, data in events:
        body += encode_vlq(tick - last)
        body += data
        last = tick
    body += encode_vlq(0) + _meta(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def midi_bytes(notes_by_channel, tempo_bpm=120, key_signature=(0, 0),
               name="Cantor", programs=None, tpq=TICKS_PER_QUARTER):
    """Return a complete Type-0 Standard MIDI File as ``bytes``."""
    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, tpq)
    events = track_events(notes_by_channel, tempo_bpm, key_signature, name,
                          programs, tpq)
    return header + write_track(events)


def midi_bytes_type1(tracks, tempo_bpm=120, key_signature=(0, 0),
                     name="Cantor", tpq=TICKS_PER_QUARTER):
    """Return a Type-1 (multi-track) Standard MIDI File as ``bytes``.

    Track 0 is a conductor track (name, tempo, time and key signature);
    ``tracks`` is a list of ``(track_name, channel, program, notes)`` and
    each becomes its own MTrk with a name, program change and its notes.
    """
    conductor = [e for e in track_events({}, tempo_bpm, key_signature, name,
                                         None, tpq)]
    chunks = [write_track(conductor)]
    for tname, ch, prog, notes in tracks:
        ev = [e for e in track_events({ch: notes}, tempo_bpm, key_signature,
                                      tname, {ch: prog}, tpq)
              if not (e[2][0] == 0xFF and e[2][1] in (0x51, 0x58, 0x59))]
        chunks.append(write_track(ev))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), tpq)
    return header + b"".join(chunks)


def piece_to_midi(piece, name=None, midi_format=0):
    """Serialise a :class:`cantor.melody.Piece` (melody ch.1, bass ch.2).

    ``midi_format=1`` writes a Type-1 file with a conductor track and one
    named track per voice instead of a single Type-0 track.
    """
    title = name or "Cantor %s seed %d" % (piece.key.name, piece.seed)
    if midi_format == 1:
        return midi_bytes_type1(
            [("Melody", MELODY_CHANNEL, MELODY_PROGRAM, piece.melody),
             ("Bass", BASS_CHANNEL, BASS_PROGRAM, piece.bass)],
            tempo_bpm=piece.tempo, key_signature=piece.key.key_signature(),
            name=title)
    if midi_format != 0:
        raise ValueError("MIDI format must be 0 or 1")
    return midi_bytes({MELODY_CHANNEL: piece.melody, BASS_CHANNEL: piece.bass},
                      tempo_bpm=piece.tempo,
                      key_signature=piece.key.key_signature(),
                      name=title,
                      programs={MELODY_CHANNEL: MELODY_PROGRAM,
                                BASS_CHANNEL: BASS_PROGRAM})


def write_midi(piece, path, name=None, midi_format=0):
    data = piece_to_midi(piece, name, midi_format)
    with open(path, "wb") as fh:
        fh.write(data)
    return len(data)
