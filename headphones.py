"""Mobile phone + earbud/headphone (e.g. AirPods) translation check.

Earbuds sit close to the eardrum, exaggerate stereo width and 2-8 kHz
harshness, reproduce little below ~50 Hz (especially open AirPods), are
often used at low volume in noisy places, and play through Bluetooth AAC
(which can create overs from hot peaks). Streaming apps on phones normalise
loudness (Spotify -14 LUFS default, Apple Music Sound Check -16 LUFS)."""
from __future__ import annotations

from targets import PROFILES


def _tip(sev, title, why, ff=None, iz=None, nx=None):
    return {"severity": sev, "title": title, "why": why, "fabfilter": ff or [], "izotope": iz or [],
            "nectar": nx or []}


def _rel(a: dict, prof: dict, ref: dict | None):
    """Band levels relative to target (reference wins), offset removed."""
    tgt = ref["band_levels"] if ref else prof["bands"]
    d = {b: a["band_levels"][b] - tgt[b] for b in tgt
         if a["band_levels"].get(b) is not None and tgt.get(b) is not None}
    off = sum(d.values()) / len(d) if d else 0
    return {b: x - off for b, x in d.items()}


def mobile_tips(a: dict, kind: str, profile: str, ref: dict | None = None) -> dict:
    prof = PROFILES[profile]
    d = _rel(a, prof, ref)
    tips, score = [], 100
    mixstage = kind == "mix"

    # 1 harshness - the No.1 earbud problem
    harsh = max(d.get("Presence", 0), d.get("Brilliance", 0))
    if harsh > 1.0:
        sev = "high" if harsh > 3 else "medium"
        score -= 20 if sev == "high" else 10
        tips.append(_tip(sev, "Harsh on earbuds (2.5-10 kHz)",
            f"Presence/brilliance is {harsh:+.1f} dB vs target. Earbuds sit right at the eardrum, so this "
            "range becomes fatiguing within a song or two.",
            ["Pro-Q 4: Dynamic Bell 3.5 kHz, Q 1.5, range -2 to -3 dB, threshold so it only acts on loud parts",
             "Pro-DS: Single-Vocal mode, 5.5-9 kHz, range 4-6 dB on the lead vocal"
             + ("" if mixstage else " (or Pro-MB band 6-10 kHz, ratio 2:1, -1.5 dB max on the master)")],
            ["Ozone Dynamic EQ: Bell 3.5 kHz, Compress, range -2 to -3 dB",
             "Ozone Spectral Shaper on 4-9 kHz, 1-2 dB" if not mixstage else "Ozone Dynamic EQ on the mix bus only as a last resort"],
            [("" if mixstage else "If you can revisit the mix, ") +
             "lead vocal - Nectar De-esser: 5.5-9 kHz, Reduction 4-6 dB",
             "Nectar EQ: Dynamic Bell 3-4 kHz, -2 dB, Q 2.0 so loud notes don't pierce on earbuds"]))
    else:
        tips.append(_tip("ok", "Top end is earbud-friendly",
                         f"Presence/brilliance is within range ({harsh:+.1f} dB)."))

    # 2 bass translation - earbuds lose sub
    sub, bass, warm = d.get("Sub", 0), d.get("Bass", 0), d.get("Warmth", 0)
    if sub - max(bass, warm) > 2.0 or (bass < -2.0 and warm < -1.0):
        score -= 15
        tips.append(_tip("medium", "Bass may disappear on AirPods",
            f"Your low end leans on deep sub (Sub {sub:+.1f}, Bass {bass:+.1f}, Warmth {warm:+.1f} dB vs "
            "target). Earbuds (especially open AirPods) reproduce little below ~50 Hz, so the bass line "
            "vanishes. Add harmonics so it is heard at 80-200 Hz.",
            ["Saturn 2 on the bass" + ("" if mixstage else " (or a low band on the master)")
             + ": 'Warm Tape' or 'Subtle Tube', Drive 15-25%, Mix 30-50%, band below 200 Hz",
             "Pro-Q 4: Bell +1.5 dB at 100-120 Hz on the bass, Q 1.0"],
            ["Ozone Exciter: low band (< 200 Hz) 'Tube' or 'Warm', Amount 20-30%",
             "Ozone EQ: Bell +1.5 dB at 100-120 Hz"]))
    elif sub > 3.0:
        score -= 8
        tips.append(_tip("low", "Lots of sub that earbuds won't play",
            f"Sub is {sub:+.1f} dB vs target. On earbuds it's inaudible but still eats limiter headroom.",
            ["Pro-Q 4: Low Cut 24 dB/oct at 25-30 Hz, Low Shelf -1 to -2 dB at 45 Hz"],
            ["Ozone EQ: Low Cut 25-30 Hz (steep), Low Shelf -1 to -2 dB at 45 Hz"]))
    else:
        tips.append(_tip("ok", "Bass should translate to earbuds",
                         "Bass energy sits in the 60-250 Hz range earbuds reproduce well."))

    # 3 width / phase - headphones exaggerate it
    s2m, corr, low = a["side_to_mid_db"], a["stereo_correlation"], a["low_side_to_mid_db"]
    if s2m > -8 or corr < 0.3:
        score -= 15
        tips.append(_tip("medium", "Very wide for headphones",
            f"Side/mid {s2m:.1f} dB, correlation {corr:.2f}. On headphones each ear hears only its own "
            "side, so wide mixes feel like a 'hole' in the middle and are tiring; AirPods 'Spatialize "
            "Stereo' can smear them further.",
            (["Mix: bring hard-panned parts (hi-hats, doubled guitars, pads) in to 60-80%; avoid single "
              "elements panned 100% with nothing opposite"] if mixstage else []) +
            ["Pro-Q 4: Side mode Bell -1.5 dB, Q 0.7 at 1-3 kHz"],
            ["Ozone Imager: Width -10 to -15 on bands above 1 kHz; check the vectorscope stays mostly vertical"]))
    if low > -18:
        score -= 10
        tips.append(_tip("medium", "Low end is in stereo",
            f"Below 120 Hz the side signal is only {abs(low):.0f} dB under the mid: bass feels lopsided "
            "and 'inside one ear' on headphones.",
            ["Pro-Q 4: Side mode Low Cut 12 dB/oct at 120 Hz"],
            ["Ozone Imager: band 1 (< 120 Hz) Width -100"]))
    if s2m <= -8 and corr >= 0.3 and low <= -18:
        tips.append(_tip("ok", "Stereo image works on headphones",
                         f"Width {s2m:.1f} dB and mono low end - comfortable on earbuds."))

    # 4 low-volume / noisy commute listening
    vocal_zone = d.get("Upper-mids", 0)
    if vocal_zone < -1.5:
        score -= 10
        tips.append(_tip("medium", "Vocal may get lost on the bus or street",
            f"Upper-mids (1-2.5 kHz) are {vocal_zone:+.1f} dB vs target. Phone listeners often play "
            "quietly in noisy places, where this range carries the lyric.",
            ["Pro-Q 4: Bell +1.5 dB at 1.8-2.2 kHz, Q 1.0 on the lead vocal" +
             ("" if mixstage else " (or +0.5 to +1 dB, Q 0.8 on the master)"),
             "Pro-C 2 'Vocal' on the vocal: Ratio 3:1, 3-5 dB GR for a steady level"],
            ["Ozone EQ: Bell +0.5 to +1 dB at 2 kHz, Q 0.8", "Ozone Dynamics: gentle mid band compression 1-2 dB"],
            ["Nectar EQ: Bell 2 kHz, +1.5 to +2 dB, Q 1.0 on the lead vocal",
             "Nectar Compressor: Ratio 3:1, 3-5 dB GR, then Nectar Auto-Level (target the chorus level) "
             "so every word stays above the noise"]))
    if a["duration_s"] >= 60 and a["loudness_range_lu"] > 8:
        score -= 10
        tips.append(_tip("low", "Quiet passages may vanish in noisy places",
            f"Loudness range is {a['loudness_range_lu']:.1f} LU. Great on a hi-fi, but on a phone in a noisy "
            "place soft verses can drop below the background noise.",
            ["Mix: automate verse vocal/instruments up 1-2 dB; Pro-C 2 'Vocal' on the lead vocal, Ratio 3:1, "
             "3-5 dB GR, plus a second Pro-C 2 'Clean' 2:1 for 1-2 dB to even out soft lines" if mixstage else
             "Pro-C 2 'Mastering': Ratio 1.5:1, Attack 30 ms, Release Auto, 1-2 dB GR, slow and gentle"],
            ["Ozone Dynamics: Ratio 1.5:1, 1-2 dB GR (upward compression in Ozone 11 also works)"],
            ["Nectar Auto-Level on the lead vocal: keeps soft verse lines audible on a noisy commute"]))

    # 5 master only: Bluetooth codec + loudness normalisation
    if not mixstage:
        tp, L = a["true_peak_dbtp"], a["integrated_lufs"]
        need = -1.5 if L > -9 else -1.0
        if tp > need:
            score -= 15
            tips.append(_tip("high", "Peaks may distort over Bluetooth",
                f"True peak {tp:+.1f} dBTP. AirPods receive AAC-encoded audio; loud masters need "
                f"{need:.1f} dBTP or lower to avoid encoder overs and crackle.",
                [f"Pro-L 2: True Peak ON, Oversampling 4x+, Output {need:.1f} dB"],
                [f"Ozone Maximizer: True Peak ON, Ceiling {need:.1f} dB; preview with Ozone's Codec Preview (AAC)"]))
        if L > -9:
            tips.append(_tip("low", "Phones will turn it down",
                f"At {L:.1f} LUFS, Spotify (default -14 LUFS) lowers it by {L + 14:.1f} dB and Apple Music "
                f"Sound Check by {L + 16:.1f} dB. Extra limiting buys no loudness on phones, only less punch.",
                ["Pro-L 2: compare with Gain 1-2 dB lower at matched loudness - often punchier on earbuds"],
                ["Ozone Maximizer: use the Loudness Target/Gain Match to compare at -14 LUFS"]))
    score = max(0, score)

    # always: listening checklist
    checks = [
        "Check on AirPods with Spatial Audio / 'Spatialize Stereo' OFF, then ON (Control Centre > long-press volume).",
        "Listen at LOW volume (about 30%) and in Transparency mode or outside: can you still hear every word?",
        "Check the first 30 seconds on the phone speaker too (mono, no bass) - the vocal and hook must survive.",
        "Headphones reveal everything: listen for clicks, breaths, edits and reverb tails cut off at the end "
        "(Nectar's breath control / gate can tame loud breaths).",
        "On your own headphones, use a crossfeed or iZotope Tonal Balance Control to avoid mixing too wide/bright.",
    ]
    return {"score": score, "tips": tips, "checks": checks}


def readiness_label(score: int) -> str:
    return "Ready" if score >= 85 else "Minor tweaks" if score >= 65 else "Needs work"
