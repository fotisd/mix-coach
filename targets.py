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
        "notes": ("Groove lives in transients and dynamics: keep the bass and kick punchy, "
                  "leave more PLR (9+ dB) than rock, avoid squashing the snare and the "
                  "rhythm-guitar 'chicken scratch' (2-5 kHz)."),
    },
}

BAND_TOLERANCE = {"Sub": 3.0, "Bass": 2.5, "Warmth": 2.0, "Low-mids": 2.0, "Mids": 2.0,
                  "Upper-mids": 2.0, "Presence": 2.0, "Brilliance": 2.5, "Air": 3.0}

STREAMING = {"Spotify": -14.0, "Apple Music": -16.0, "YouTube": -14.0, "Amazon Music": -14.0,
             "Tidal": -14.0}
