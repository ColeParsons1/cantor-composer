"""Cantor: algorithmic composition with Markov melodies, voice-leading rules
and MIDI export.

Modules:
    theory     -- keys, modes, scale degrees, diatonic triads
    markov     -- seeded 1st/2nd-order Markov chains + built-in corpus
    melody     -- harmony plan, rhythm, phrase/cadence-aware melody, compose()
    voicelead  -- rule checker and Viterbi bass-line generator
    midi       -- Type-0 Standard MIDI File writer (VLQs, note on/off)
    report     -- text and HTML (piano roll + Web Audio player) reports
    cli        -- command-line entry point
"""

__version__ = "0.1.0"
