"""Genre profiles. Values are practical starting targets for modern releases,
not laws - a reference track you love always wins over a genre guide.

Band targets are average 1/3-octave levels (dB) relative to the 40 Hz-16 kHz
mean, i.e. the same scale analysis.band_levels() produces."""

PROFILES = {
    "Indie rock (modern)": {
        "master_lufs": (-9.5, -7.5),
        "master_tp_max": -1.0,
        "min_plr": 8.0,           # below this the master is likely over-limited
        "lra": (4.0, 9.0),
        "mix_peak": (-6.0, -3.0),
        "mix_lufs": (-20.0, -14.0),
        "side_to_mid": (-14.0, -6.0),
        "bands": {"Sub": 2.0, "Bass": 4.0, "Warmth": 2.5, "Low-mids": 1.0, "Mids": 0.0,
                  "Upper-mids": -1.5, "Presence": -3.5, "Brilliance": -6.5, "Air": -10.5},
        "width_tip": ("Indie rock relies on wide double-tracked guitars.",
                      "Pan rhythm-guitar doubles hard L/R (two real takes, not copies) and keep "
                      "bass, kick, snare and lead vocal centre."),
        "notes": ("Guitars and drums drive the track: keep 250-500 Hz controlled so "
                  "double-tracked guitars stay wide and clear, let the snare crack around "
                  "2-4 kHz, and keep the vocal on top of the guitars rather than buried. "
                  "Modern indie rock masters sit around -9 to -8 LUFS with -1 dBTP ceilings; "
                  "the Greek classics (Trypes, Xylina Spathia, Pavlidis) are warmer and more "
                  "dynamic - keep their mid-range character but add modern low-end tightness, "
                  "top-end clarity and loudness."),
    },
    "Pop rock": {
        "master_lufs": (-9.0, -7.0),
        "master_tp_max": -1.0,
        "min_plr": 7.5,
        "lra": (4.0, 8.0),
        "mix_peak": (-6.0, -3.0),
        "mix_lufs": (-20.0, -14.0),
        "side_to_mid": (-13.0, -6.0),
        "bands": {"Sub": 2.5, "Bass": 4.0, "Warmth": 2.0, "Low-mids": 0.5, "Mids": 0.0,
                  "Upper-mids": -1.0, "Presence": -3.0, "Brilliance": -5.5, "Air": -9.0},
        "width_tip": ("Pop rock wants a wide, polished stereo field around a centred vocal.",
                      "Pan guitar doubles and keys wide, keep lead vocal, kick, snare and bass centre."),
        "notes": ("Vocal-forward and polished: slightly brighter top end and tighter low-mids "
                  "than indie rock, consistent chorus loudness, -8 to -7 LUFS masters are common."),
    },
    "Funk / groove": {
        "master_lufs": (-10.5, -8.5),
        "master_tp_max": -1.0,
        "min_plr": 9.0,
        "lra": (5.0, 10.0),
        "mix_peak": (-6.0, -3.0),
        "mix_lufs": (-20.0, -14.0),
        "side_to_mid": (-15.0, -7.0),
        "bands": {"Sub": 2.0, "Bass": 5.0, "Warmth": 2.5, "Low-mids": 0.0, "Mids": -0.5,
                  "Upper-mids": -1.0, "Presence": -3.0, "Brilliance": -6.0, "Air": -10.0},
        "width_tip": ("Funk sounds best with a tight centre and rhythm parts spread around it.",
                      "Pan the rhythm guitar and keys to opposite sides (60-80%), keep bass, kick, "
                      "snare and vocal centre."),
        "notes": ("Groove lives in transients and dynamics: keep the bass and kick punchy, "
                  "leave more PLR (9+ dB) than rock, avoid squashing the snare and the "
                  "rhythm-guitar 'chicken scratch' (2-5 kHz)."),
    },

    "Entechno (Greek art-song)": {
        # Style of Sokratis Malamas, Delivorias: lyric-first vocal over acoustic/electric
        # guitars, piano, keys/synth, bass and drums, sometimes trumpet/horns and accordion.
        "master_lufs": (-11.5, -9.0),
        "master_tp_max": -1.0,
        "min_plr": 10.0,          # acoustic instruments and drums need breathing room
        "lra": (5.0, 11.0),
        "mix_peak": (-6.0, -3.0),
        "mix_lufs": (-22.0, -15.0),
        "side_to_mid": (-16.0, -8.0),
        "bands": {"Sub": 0.5, "Bass": 3.0, "Warmth": 3.0, "Low-mids": 1.5, "Mids": 0.5,
                  "Upper-mids": -0.5, "Presence": -3.5, "Brilliance": -7.0, "Air": -10.5},
        "width_tip": ("Entechno sounds natural and intimate: a centred vocal with the band placed "
                      "around it like musicians in a room.",
                      "Pan acoustic and electric guitar to opposite sides (50-80%), piano in stereo but "
                      "not extreme, keys/synth pads wide and low in level, trumpet/horns and accordion "
                      "off-centre (20-40%) opposite the main guitar; keep vocal, kick, snare and bass "
                      "centre. A short room/plate reverb glues the ensemble."),
        "source_tips": {
            "Sub": ("High-pass guitars, piano right hand, keys, horns, accordion and vocal at 80-120 Hz; "
                    "check synth bass/pads aren't adding hidden sub.",
                    "Let bass and kick carry 50-70 Hz (+2 dB on the kick at 60 Hz or a little bass saturation); "
                    "don't add sub to acoustic instruments."),
            "Bass": ("Acoustic guitar boom and piano left hand: dynamic cut at 100-150 Hz on them; then "
                     "balance kick vs bass (sidechain the bass 1-2 dB from the kick if they fight).",
                     "Raise the bass 1-2 dB or add 80-100 Hz to bass or kick."),
            "Warmth": ("Build-up of acoustic guitar, piano and accordion: 2-3 dB cut at 180-250 Hz on "
                       "them (not on the vocal).",
                       "Ease high-pass filters on acoustic guitar, piano and vocal; +1-2 dB at 200 Hz on the "
                       "vocal adds chest."),
            "Low-mids": ("Boxiness/mud: cut 300-450 Hz on acoustic guitar, accordion, piano and toms; a "
                         "small cut on electric guitar too.",
                         "Add 300-400 Hz body to acoustic guitar, snare and piano so the mix isn't thin."),
            "Mids": ("Honky/nasal: broad 1-2 dB cut at 800 Hz-1 kHz on accordion, horns or electric guitar.",
                     "Bring back 700-900 Hz on vocal, piano and electric guitar for a present, 'in the room' sound."),
            "Upper-mids": ("Accordion reeds, trumpet and electric guitar crowd 1.5-2.5 kHz: cut there on them "
                           "to leave room for the vocal.",
                           "Lift 1.5-2.5 kHz on the vocal so every word of the lyric is clear."),
            "Presence": ("Harsh trumpet/horns, accordion or steel-string attack: dynamic EQ at 2.5-4 kHz on "
                         "them; check snare and cymbals.",
                         "Lift 3-4 kHz on vocal and snare, a little on acoustic guitar for articulation."),
            "Brilliance": ("De-ess the vocal (Pro-DS 5-8 kHz), tame hi-hats/cymbals and acoustic string squeak.",
                           "Gentle 6-8 kHz shelf on acoustic guitar, overheads and vocal."),
            "Air": ("Too much sizzle on cymbals, synths or vocal: soften their 10 kHz+ shelves.",
                    "Smooth 12 kHz high shelf (+1-2 dB) on vocal, acoustic guitar and overheads."),
        },
        "notes": ("Lyric and voice come first: keep the vocal warm and fully intelligible (1.5-3 kHz) "
                  "above acoustic/electric guitars, piano, keys and synths. Control acoustic-guitar and "
                  "piano boom (100-250 Hz), mud from guitars/accordion (300-450 Hz), and give trumpet, "
                  "horns and accordion their own space so they don't mask the vocal at 1.5-3 kHz. "
                  "Masters are less loud and more dynamic than rock: around -11 to -9 LUFS with a PLR "
                  "of 10 dB or more, so drums and acoustic instruments breathe. Modern Malamas and "
                  "Delivorias records are warm and natural rather than bright and loud."),
    },
}

BAND_TOLERANCE = {"Sub": 3.0, "Bass": 2.5, "Warmth": 2.0, "Low-mids": 2.0, "Mids": 2.0,
                  "Upper-mids": 2.0, "Presence": 2.0, "Brilliance": 2.5, "Air": 3.0}

STREAMING = {"Spotify": -14.0, "Apple Music": -16.0, "YouTube": -14.0, "Amazon Music": -14.0,
             "Tidal": -14.0}
