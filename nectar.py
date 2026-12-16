"""iZotope Nectar settings for the lead vocal (written for Nectar 5; module
names follow Nectar's EQ, Compressor, De-esser, Saturation, Auto-Level,
Dimension and Reverb modules)."""
from __future__ import annotations

# band -> (too much in the mix, not enough in the mix)
VOCAL_EQ = {
    "Sub": (["Nectar EQ: High-pass 80-100 Hz, 24 dB/oct on lead and backing vocals"], []),
    "Bass": (["Nectar EQ: High-pass 90-120 Hz on lead vocal, 120-150 Hz on backing vocals"], []),
    "Warmth": (["Nectar EQ: Bell 200 Hz, -2 dB, Q 1.2 (proximity boom)"],
               ["Nectar EQ: Bell 180-220 Hz, +1.5 dB, Q 1.0",
                "Nectar Saturation: 'Warm'/'Tape' style, Amount 15-20% for chest"]),
    "Low-mids": (["Nectar EQ: Bell 350-450 Hz, -2 to -3 dB, Q 1.5 (boxy/room sound)"],
                 ["Nectar EQ: Bell 300 Hz, +1 dB, Q 1.0"]),
    "Mids": (["Nectar EQ: Bell 800 Hz-1 kHz, -1.5 to -2 dB, Q 1.2 (nasal)"],
             ["Nectar EQ: Bell 900 Hz, +1 dB, Q 1.0"]),
    "Upper-mids": (["Nectar EQ: Dynamic Bell 1.5-2 kHz, -1.5 dB, Q 1.5 (only if the vocal sounds honky)"],
                   ["Nectar EQ: Bell 2 kHz, +1.5 to +2 dB, Q 1.0",
                    "Nectar Compressor: Ratio 3:1, Attack 10 ms, Release 80 ms, 3-5 dB GR"]),
    "Presence": (["Nectar EQ: Dynamic Bell 3-4 kHz, -2 dB, Q 2.0 (harshness on loud notes)"],
                 ["Nectar EQ: Bell 3.5 kHz, +1.5 dB, Q 1.0"]),
    "Brilliance": (["Nectar De-esser: 5.5-9 kHz, Reduction 4-6 dB (Spectral mode if available)"],
                   ["Nectar EQ: High Shelf 8 kHz, +1.5 dB"]),
    "Air": (["Nectar EQ: lower any air shelf 1-2 dB above 10 kHz, then check the De-esser"],
            ["Nectar EQ: High Shelf 12 kHz, +1.5 to +2 dB (smooth/Baxandall shape)"]),
}


def for_band(band: str, too_much: bool, stage: str) -> list:
    lines = VOCAL_EQ.get(band, ([], []))[0 if too_much else 1]
    if not lines:
        return []
    prefix = "Lead vocal - " if stage == "mix" else "If you can revisit the mix, lead vocal - "
    return [prefix + x for x in lines]


# FabFilter equivalents for the same lead-vocal moves (always shown first)
FF_VOCAL = {
    "Sub": (["Pro-Q 4 on the lead vocal: Low Cut 80-100 Hz, 24 dB/oct (backing vocals 120-150 Hz)"], []),
    "Bass": (["Pro-Q 4 on the lead vocal: Low Cut 90-120 Hz, 24 dB/oct"], []),
    "Warmth": (["Pro-Q 4 on the lead vocal: Bell 200 Hz, -2 dB, Q 1.2 (Dynamic if the boom comes and goes)"],
               ["Pro-Q 4 on the lead vocal: Bell 180-220 Hz, +1.5 dB, Q 1.0",
                "Saturn 2 on the lead vocal: 'Warm Tape', Drive 10-20%, Mix 20-30%"]),
    "Low-mids": (["Pro-Q 4 on the lead vocal: Bell 350-450 Hz, -2 to -3 dB, Q 1.5"],
                 ["Pro-Q 4 on the lead vocal: Bell 300 Hz, +1 dB, Q 1.0"]),
    "Mids": (["Pro-Q 4 on the lead vocal: Bell 800 Hz-1 kHz, -1.5 to -2 dB, Q 1.2"],
             ["Pro-Q 4 on the lead vocal: Bell 900 Hz, +1 dB, Q 1.0"]),
    "Upper-mids": (["Pro-Q 4 on the lead vocal: Dynamic Bell 1.5-2 kHz, range -1.5 dB, Q 1.5"],
                   ["Pro-Q 4 on the lead vocal: Bell 2 kHz, +1.5 to +2 dB, Q 1.0",
                    "Pro-C 2 on the lead vocal: Style 'Vocal', Ratio 3:1, Attack 10 ms, Release 80 ms, 3-5 dB GR"]),
    "Presence": (["Pro-Q 4 on the lead vocal: Dynamic Bell 3-4 kHz, range -2 dB, Q 2.0"],
                 ["Pro-Q 4 on the lead vocal: Bell 3.5 kHz, +1.5 dB, Q 1.0"]),
    "Brilliance": (["Pro-DS on the lead vocal: Single Vocal mode, 5.5-9 kHz, Range 4-6 dB, Lookahead ON"],
                   ["Pro-Q 4 on the lead vocal: High Shelf 8 kHz, +1.5 dB"]),
    "Air": (["Pro-Q 4 on the lead vocal: lower any air shelf 1-2 dB above 10 kHz, then check Pro-DS"],
            ["Pro-Q 4 on the lead vocal: High Shelf 12 kHz, +1.5 to +2 dB, Q 0.7"]),
}


def ff_for_band(band: str, too_much: bool, stage: str) -> list:
    lines = FF_VOCAL.get(band, ([], []))[0 if too_much else 1]
    if not lines:
        return []
    prefix = "" if stage == "mix" else "If you can revisit the mix: "
    return [prefix + x for x in lines]
