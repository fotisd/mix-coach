"""Turns measurements into concrete, plugin-specific advice.

1) rule_based_findings(): deterministic findings with exact starting settings
   for FabFilter (Pro-Q 4, Pro-C 2, Pro-L 2, Pro-DS, Pro-MB) and
   iZotope Ozone 11 (EQ, Dynamic EQ, Maximizer, Imager, Dynamics).
2) ai_advice(): optional - sends the numbers + findings to an LLM
   (Azure OpenAI or OpenAI) for a prioritised, musical write-up.
"""
from __future__ import annotations

import json
import math
import os

from analysis import BANDS
from targets import BAND_TOLERANCE, PROFILES, STREAMING
import nectar

BAND_INFO = {name: (lo, hi, desc) for lo, hi, name, desc in BANDS}
SEV_ORDER = {"high": 0, "medium": 1, "low": 2, "ok": 3}


def _f(x: float) -> str:
    return f"{x:,.0f} Hz" if x < 1000 else f"{x / 1000:.1f} kHz".replace(".0 kHz", " kHz")


def _finding(stage, area, severity, title, detail, fabfilter=None, izotope=None, nectar_=None):
    return {"stage": stage, "area": area, "severity": severity, "title": title,
            "detail": detail, "fabfilter": fabfilter or [], "izotope": izotope or [],
            "nectar": nectar_ or []}


# --------------------------------------------------------------------------
# Tonal balance
# --------------------------------------------------------------------------
def _eq_move(name: str, dev: float, stage: str):
    """Return (fabfilter, izotope) EQ instructions for a band deviation."""
    lo, hi, _ = BAND_INFO[name]
    fc = math.sqrt(lo * min(hi, 16000))
    cut = dev > 0
    # mastering moves are gentle; mix moves can be bigger (and ideally on the source)
    scale, cap = (0.5, 3.0) if stage == "master" else (0.7, 6.0)
    gain = -math.copysign(min(cap, max(0.5, abs(dev) * scale)), dev)
    gain = round(gain * 2) / 2
    q = 0.8 if stage == "master" else 1.2   # bands are ~1 octave wide: keep moves broad
    if name in ("Sub",):
        shape_ff, freq = "Low Shelf", 60 if cut else 55
        ff = f"Pro-Q 4: {shape_ff} at {freq} Hz, gain {gain:+.1f} dB, Q 0.7 (Stereo)"
        iz = f"Ozone EQ: Low Shelf (Analog mode) at {freq} Hz, gain {gain:+.1f} dB, Q 0.7"
        if cut:
            ff += "; plus a 24 dB/oct Low Cut at 25-28 Hz to clear inaudible rumble"
    elif name == "Air":
        ff = f"Pro-Q 4: High Shelf at 10 kHz, gain {gain:+.1f} dB, Q 0.7 (Stereo)"
        iz = f"Ozone EQ: Baxandall/High Shelf (Analog mode) at 10 kHz, gain {gain:+.1f} dB"
    else:
        ff = f"Pro-Q 4: Bell at {_f(fc)}, gain {gain:+.1f} dB, Q {q} (Stereo)"
        iz = f"Ozone EQ: Bell (Analog mode) at {_f(fc)}, gain {gain:+.1f} dB, Q {q}"
        if cut and name in ("Low-mids", "Presence", "Brilliance"):
            ff = (f"Pro-Q 4: Bell at {_f(fc)}, Q {q}, set to Dynamic: range {gain:+.1f} dB, "
                  f"threshold so it only works on the loud/dense passages (Auto threshold is a "
                  f"good start)")
            iz = (f"Ozone Dynamic EQ: Bell at {_f(fc)}, Q {q}, Compress mode, range "
                  f"{gain:+.1f} dB, threshold so it reacts 1-3 dB on the dense sections")
    return ff, iz


# (too much, not enough) - where to fix it in the mix
SOURCE_TIPS = {
    "Sub": ("High-pass guitars, vocals and overheads at 80-120 Hz; check kick vs bass sub energy.",
            "Add sub to the kick (Pro-Q 4 bell +2-3 dB at 50-60 Hz) or a sub-octave/saturation on the bass."),
    "Bass": ("Balance kick and bass faders first; sidechain-duck the bass 1-3 dB from the kick if they fight.",
             "Lift the bass guitar 1-2 dB or boost 80-100 Hz on the kick; check guitars are not high-passed too high."),
    "Warmth": ("Usually bass and rhythm-guitar build-up: cut 150-250 Hz on the guitars rather than the bus.",
               "Guitars or bass may be too thin: ease their high-pass filters or add 2 dB at 150-200 Hz on the bass."),
    "Low-mids": ("Classic indie-rock mud: 2-4 dB cuts at 300-450 Hz on each rhythm guitar and on toms/room mics.",
                 "The mix may sound thin: give guitars/snare body with +1-2 dB at 300-400 Hz, or reduce cuts there."),
    "Mids": ("Boxy guitars or vocal: a broad 1-2 dB cut at 700-900 Hz on the guitars.",
             "Scooped guitars: bring back 600-900 Hz on rhythm guitars so they cut through like the classic records."),
    "Upper-mids": ("Guitar honk/bite: cut 1.5-2.5 kHz on guitars and keep the vocal clear of them.",
                   "Lift 1.5-2 kHz on the lead vocal or guitars for bite and intelligibility."),
    "Presence": ("Harshness: tame guitars at 3-4 kHz (dynamic EQ) and check cymbals/snare.",
                 "Dull attack: lift snare crack and vocal presence at 3-4 kHz by 1-2 dB."),
    "Brilliance": ("Cymbals and sibilance: control hats/overheads and de-ess the vocal (Pro-DS, 5.5-9 kHz).",
                   "Lift overheads/hats or add a 6-8 kHz shelf on the vocal."),
    "Air": ("Too much sizzle on overheads or vocal: soften their 10 kHz+ shelves.",
            "Add a 10-12 kHz high shelf on vocal and overheads - cleaner than doing it on the bus."),
}


def _tonal_findings(a: dict, targets: dict, stage: str, ref_name: str | None,
                    mix_tips: bool = False, prof: dict | None = None):
    out = []
    bands = a["band_levels"]
    devs = {}
    for name, tgt in targets.items():
        v = bands.get(name)
        if v is None or tgt is None:
            continue
        devs[name] = v - tgt
    if not devs:
        return out
    # remove any overall tilt offset so we compare shape, not level
    off = sum(devs.values()) / len(devs)
    against = f"the reference '{ref_name}'" if ref_name else "the genre target"
    for name, dev in devs.items():
        dev -= off
        tol = BAND_TOLERANCE[name]
        if abs(dev) <= tol:
            continue
        lo, hi, desc = BAND_INFO[name]
        sev = "high" if abs(dev) > tol * 2 else "medium"
        word = "too much" if dev > 0 else "not enough"
        ff, iz = _eq_move(name, dev, stage)
        detail = (f"{name} ({_f(lo)}-{_f(hi)}: {desc}) is {abs(dev):.1f} dB "
                  f"{'above' if dev > 0 else 'below'} {against}.")
        if stage == "mix" or mix_tips:
            tips = ((prof or {}).get("source_tips") or {}).get(name) or SOURCE_TIPS[name]
            tip = tips[0 if dev > 0 else 1]
            detail += (" Fix at the source in the mix: " if stage == "master" else " ") + tip
        out.append(_finding(stage, "Tonal balance", sev, f"{word.capitalize()} {name.lower()}",
                            detail, [ff] + nectar.ff_for_band(name, dev > 0, stage), [iz],
                            nectar.for_band(name, dev > 0, stage)))
    return out


# --------------------------------------------------------------------------
# Master checks
# --------------------------------------------------------------------------
def _master_findings(m: dict, prof: dict):
    out = []
    lo, hi = prof["master_lufs"]
    L, tp, plr = m["integrated_lufs"], m["true_peak_dbtp"], m["plr_db"]
    ceiling = prof["master_tp_max"]

    if L < lo:
        need = round(lo + 0.5 - L, 1) if (lo + 0.5) <= hi else round(lo - L, 1)
        if plr - need >= prof["min_plr"]:
            out.append(_finding(
                "master", "Loudness", "medium" if need < 3 else "high",
                f"Master is quiet for the genre ({L:.1f} LUFS)",
                f"Target {lo:.0f} to {hi:.0f} LUFS integrated. You have room: PLR is {plr:.1f} dB, "
                f"so about +{need:.1f} dB more limiting keeps PLR above {prof['min_plr']:.0f} dB.",
                [f"Pro-L 2: Gain +{need:.1f} dB, Style 'Modern' (or 'Transparent' for funk), "
                 f"Lookahead 1.0 ms, Attack 0 ms, Release 40 ms, True Peak ON, Oversampling 4x, "
                 f"Output Level {ceiling:.1f} dBTP. Aim for <= 3 dB peak gain reduction."],
                [f"Ozone Maximizer: IRC IV 'Modern' (or IRC III 'Balanced'), lower Threshold by "
                 f"{need:.1f} dB, Character 3-4, Ceiling {ceiling:.1f} dB, True Peak ON, "
                 f"Transient Emphasis 10-20% to keep the snare."]))
        else:
            out.append(_finding(
                "master", "Loudness", "high",
                f"Master is quiet ({L:.1f} LUFS) but already dense",
                f"Reaching {lo:.0f} LUFS with the limiter alone would push PLR to "
                f"{plr - need:.1f} dB (squashed). Share the gain across stages instead.",
                ["Before the limiter: Pro-C 2 style 'Bus' (or 'Mastering'), Ratio 2:1, Attack 30 ms, "
                 "Release Auto, Knee 12 dB, 1-2 dB gain reduction; Saturn 2 'Gentle Saturation' "
                 "Mix 20-30% for density; then Pro-L 2 'Modern' with only 2-3 dB reduction."],
                ["Ozone Dynamics (Compressor) Ratio 1.5-2:1, Attack 30 ms, Release 150 ms, "
                 "1-2 dB GR; Ozone Exciter 'Tape' Mix 20%; then Maximizer IRC IV with 2-3 dB GR."]))
    elif L > hi + 0.5:
        over = round(L - hi, 1)
        out.append(_finding(
            "master", "Loudness", "high" if L > hi + 2 else "medium",
            f"Master is louder than needed ({L:.1f} LUFS)",
            f"Streaming services turn it down anyway (Spotify by {L - STREAMING['Spotify']:.1f} dB). "
            f"Backing off ~{over:.1f} dB returns punch, especially kick and snare.",
            [f"Pro-L 2: reduce Gain by {over:.1f} dB; if you like the sound, try Style 'Dynamic' "
             f"or 'Allround' with Release 80-150 ms for less pumping."],
            [f"Ozone Maximizer: raise Threshold by {over:.1f} dB; try IRC III 'Balanced' and "
             f"Transient Emphasis 20-30%."]))
    else:
        out.append(_finding("master", "Loudness", "ok",
                            f"Loudness on target ({L:.1f} LUFS)",
                            f"Within the {lo:.0f} to {hi:.0f} LUFS range for the genre."))

    if tp > ceiling:
        out.append(_finding(
            "master", "Peaks", "high" if tp > 0 else "medium",
            f"True peak too high ({tp:+.1f} dBTP)",
            f"Ceiling should be {ceiling:.1f} dBTP or lower to avoid distortion after MP3/AAC "
            f"encoding on streaming services.",
            [f"Pro-L 2: True Peak Limiting ON, Oversampling 4x (8x for the export), "
             f"Output Level {ceiling:.1f} dB."],
            [f"Ozone Maximizer: True Peak ON, Ceiling {ceiling:.1f} dB."]))
    if m["clipped_runs"] > 0:
        out.append(_finding(
            "master", "Peaks", "high", f"Clipping detected ({m['clipped_runs']} clipped runs)",
            "Consecutive full-scale samples mean hard clipping in the file (export or limiter "
            "with True Peak off). It sounds crunchy on transients.",
            ["Pro-L 2 last in chain with True Peak ON; export 24-bit; leave 0.1-0.3 dB extra headroom."],
            ["Ozone Maximizer last in chain with True Peak ON; check Dither is on for 16-bit exports."]))
    if plr < prof["min_plr"]:
        out.append(_finding(
            "master", "Dynamics", "high" if plr < prof["min_plr"] - 2 else "medium",
            f"Over-limited (PLR {plr:.1f} dB)",
            f"Peak-to-loudness ratio below {prof['min_plr']:.0f} dB usually means flattened "
            f"drums and a tiring sound.",
            ["Pro-L 2: reduce Gain until peak GR is <= 3 dB, Attack 0-1 ms, Release 30-60 ms, "
             "Channel Linking Transients 75% / Release 100%. Get the remaining loudness from "
             "Pro-C 2 'Bus' 2:1 (1-2 dB GR) earlier in the chain."],
            ["Ozone Maximizer: raise Threshold, use Transient Emphasis 20-30% and "
             "'Learn Threshold' against your loudness target, then compare level-matched."]))
    lra_lo, lra_hi = prof["lra"]
    if m["duration_s"] >= 60:  # LRA is meaningless on short clips
        if m["loudness_range_lu"] < lra_lo:
            out.append(_finding("master", "Dynamics", "low",
                                f"Little macro-dynamics (LRA {m['loudness_range_lu']:.1f} LU)",
                                "Verses and choruses sit at almost the same level. Automate the "
                                "mix (verse vocals/guitars down 1-2 dB) rather than relying on the master."))
    return out


def _stereo_findings(a: dict, prof: dict, stage: str):
    out = []
    lo, hi = prof["side_to_mid"]
    s2m, low, corr = a["side_to_mid_db"], a["low_side_to_mid_db"], a["stereo_correlation"]
    if low > -18:
        out.append(_finding(
            stage, "Stereo", "high" if low > -12 else "medium",
            "Low end is not mono enough",
            f"Below 120 Hz the side signal is only {abs(low):.0f} dB under the mid. Kick and bass "
            f"should be centred for punch and vinyl/club/mono playback.",
            ["Pro-Q 4: band in Side mode, Low Cut 12 dB/oct at 100-120 Hz "
             "(or Low Shelf -6 dB at 120 Hz Side-only)."],
            ["Ozone Imager: split band at 120 Hz, Band 1 width -100 (mono) "
             "and Stereoize off on band 1."]))
    if s2m < lo:
        out.append(_finding(
            stage, "Stereo", "medium", f"Narrow stereo image (side/mid {s2m:.1f} dB)",
            prof.get("width_tip", ("A wider image would suit the genre.", ""))[0] + (
                " " + prof.get("width_tip", ("", ""))[1] if stage == "mix" else ""),
            ["Pro-Q 4: Side-mode High Shelf +1 to +1.5 dB at 4 kHz (adds width only where it is safe)."],
            ["Ozone Imager: Width +10 to +20 on the bands above 1 kHz, keep band 1 at 0 or mono."]))
    elif s2m > hi:
        out.append(_finding(
            stage, "Stereo", "medium", f"Very wide image (side/mid {s2m:.1f} dB)",
            "Risk of a hollow centre and weak vocal/snare on phones and mono speakers.",
            ["Pro-Q 4: Side-mode Bell -1.5 dB, Q 0.7 at 1-2 kHz or a broad Side low shelf."],
            ["Ozone Imager: reduce Width 10-20 on mid bands."]))
    if corr < 0.2:
        out.append(_finding(
            stage, "Stereo", "high", f"Phase/mono compatibility risk (correlation {corr:.2f})",
            f"Folding to mono loses {a['mono_loudness_drop_lu']:.1f} LU. Check for out-of-phase "
            f"mics (snare top/bottom, guitar 2-mic setups) and stereo wideners.",
            ["Pro-Q 4: check in Mid/Side and solo Side to find the culprit; polarity-flip the "
             "offending track in the DAW."],
            ["Ozone Imager: use the vectorscope; reduce width on the band with negative correlation."]))
    return out


def _mix_findings(mx: dict, prof: dict):
    out = []
    plo, phi = prof["mix_peak"]
    pk, plr = mx["true_peak_dbtp"], mx["plr_db"]
    if pk > phi:
        out.append(_finding(
            "mix", "Headroom", "high" if pk > -1 else "medium",
            f"Mix is too hot for mastering (peaks {pk:+.1f} dBTP)",
            f"Leave headroom: peaks between {plo:.0f} and {phi:.0f} dBFS give the mastering chain room.",
            ["Lower the master fader (or a Pro-Q 4 output gain) by "
             f"{pk - (plo + phi) / 2:.1f} dB; do not use Pro-L 2 on the mix bus for the version you master."],
            ["Lower the mix-bus output; bypass Ozone Maximizer on the mix you hand to mastering."]))
    if plr < 11:
        out.append(_finding(
            "mix", "Dynamics", "medium", f"Mix already looks compressed/limited (PLR {plr:.1f} dB)",
            "A limiter or heavy bus compression on the mix leaves the master little to work with.",
            ["Mix bus: Pro-C 2 'Bus' style, Ratio 2:1, Attack 10-30 ms, Release Auto, max 2 dB GR is fine; "
             "remove Pro-L 2 before export."],
            ["Ozone on mix bus: keep only gentle Dynamics (1-2 dB GR); remove Maximizer before export."]))
    if mx["dc_offset_db"] > -50:
        out.append(_finding("mix", "Technical", "low", "DC offset present",
                            "Wastes headroom. Add a low cut at 20 Hz on the bus or find the source track.",
                            ["Pro-Q 4: Low Cut 20 Hz, 12 dB/oct."], ["Ozone EQ: Low Cut 20 Hz."]))
    return out


def _compare_findings(mx: dict, ms: dict):
    out = []
    gain = ms["integrated_lufs"] - mx["integrated_lufs"]
    dplr = mx["plr_db"] - ms["plr_db"]
    detail = (f"Mastering added {gain:+.1f} LU and reduced PLR by {dplr:.1f} dB "
              f"({mx['plr_db']:.1f} -> {ms['plr_db']:.1f} dB).")
    sev = "ok"
    ff, iz = [], []
    if dplr > 6:
        sev = "high"
        detail += " That is heavy limiting: transients (kick/snare) lose impact."
        ff = ["Split the gain: Pro-C 2 'Bus' 2:1 for 1-2 dB, a clipper/Saturn 2 for 1-2 dB, "
              "Pro-L 2 for the last 2-3 dB."]
        iz = ["Ozone Dynamics 1-2 dB + Maximizer IRC IV 2-3 dB with Transient Emphasis 20%."]
    elif dplr > 4:
        sev = "medium"
        detail += " Moderate limiting - check the snare still cracks at matched loudness."
    out.append(_finding("compare", "Mix vs master", sev, "What your mastering changed", detail, ff, iz))
    # tonal changes made by mastering
    changes = []
    for name, v in ms["band_levels"].items():
        a, b = mx["band_levels"].get(name), v
        if a is not None and b is not None and abs(b - a) >= 1.0:
            changes.append(f"{name} {b - a:+.1f} dB")
    if changes:
        out.append(_finding("compare", "Mix vs master", "low", "Tonal changes made in mastering",
                            "Relative to the mix: " + ", ".join(changes) + ". Make sure these are "
                            "intentional (EQ, saturation or limiter colour)."))
    dw = ms["side_to_mid_db"] - mx["side_to_mid_db"]
    if abs(dw) >= 1.5:
        out.append(_finding("compare", "Mix vs master", "low", "Width changed in mastering",
                            f"Side/mid changed by {dw:+.1f} dB between mix and master."))
    return out


def rule_based_findings(mix: dict | None, master: dict | None, reference: dict | None,
                        profile_name: str) -> list:
    prof = PROFILES[profile_name]
    ref_name = reference["name"] if reference else None
    ref_targets = dict(reference["band_levels"]) if reference else prof["bands"]
    findings = []
    if master and looks_unlimited(master):
        findings.append(_finding(
            "master", "Export check", "high", "This master looks unlimited - check your export",
            unlimited_warning(master).replace("**", ""),
            ["Put Pro-L 2 as the LAST insert on the Stereo Out (not the Control Room), "
             "then re-export with the Stereo Out as the source."],
            ["Put Ozone (Maximizer last) as the last insert on the Stereo Out (not the "
             "Control Room), then re-export with the Stereo Out as the source."]))
    if master:
        findings += _master_findings(master, prof)
        findings += _tonal_findings(master, ref_targets, "master", ref_name,
                                    mix_tips=mix is not None, prof=prof)
        findings += _stereo_findings(master, prof, "master")
    if mix:
        findings += _mix_findings(mix, prof)
        if not master:  # with a master, tonal advice is given once (on the master + mix tips)
            findings += _tonal_findings(mix, ref_targets, "mix", ref_name, prof=prof)
        if not master:
            findings += _stereo_findings(mix, prof, "mix")
    if mix and master:
        findings += _compare_findings(mix, master)
    findings.sort(key=lambda f: SEV_ORDER[f["severity"]])
    return findings


# --------------------------------------------------------------------------
# LLM write-up
# --------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a senior mixing and mastering engineer coaching an artist working in
the genre given in genre_profile. You receive objective measurements (BS.1770 loudness, true peak, PLR, 1/3-octave
band balance relative to the 40 Hz-16 kHz mean, stereo metrics) for their MIX and/or MASTER,
optionally a REFERENCE track, plus a list of rule-based findings.

Write practical feedback in Markdown:
1. "Verdict" - 3 sentences max: what is good, the 1-3 changes that matter most.
2. "Priority fixes" - numbered, most important first. For EACH fix give: what you measured
   (quote the number), why it matters musically, and EXACT starting settings for the plugins
   the user prefers: FabFilter (Pro-Q 4, Pro-C 2, Pro-L 2, Pro-MB, Pro-DS, Saturn 2) and/or
   iZotope Ozone 11 (EQ, Dynamic EQ, Dynamics, Maximizer, Imager, Exciter) and,
   for anything involving the lead vocal, iZotope Nectar 5 (EQ, Compressor, De-esser,
   Saturation, Auto-Level, Dimension, Reverb). FabFilter settings are MANDATORY for every fix (the user mostly uses
   FabFilter); add the iZotope/Nectar equivalents after them. Settings must
   include type/style, frequency, gain, Q, threshold/range, ratio, attack, release, ceiling
   as relevant. Say whether to fix it in the MIX (which instrument) or on the MASTER.
3. "Suggested mastering chain" - ordered plugin chain with settings, adapted to the user's
   current chain if they provided it.
4. "Phone + earbuds (AirPods)" - SEPARATE tips to optimise for mobile listening on earbuds:
   harshness 2.5-10 kHz, bass audibility via 80-200 Hz harmonics, headphone-friendly width and
   mono low end, vocal clarity at low volume in noisy places, and (for masters) -1 to -1.5 dBTP
   for Bluetooth AAC and loudness normalisation on phones. Use the phone/earbuds findings.
5. "Check by ear" - 3 short listening checks (include one on AirPods).
Rules: never invent measurements; frame settings as starting points to fine-tune by ear;
prefer small mastering moves (<= 3 dB EQ); be concise and specific; no generic theory."""


def _client():
    """Return (client, model) for Azure OpenAI or OpenAI, or (None, reason)."""
    try:
        from openai import AzureOpenAI, OpenAI  # type: ignore
    except ImportError:
        return None, "The 'openai' package is not installed."
    if os.getenv("AZURE_OPENAI_ENDPOINT") and os.getenv("AZURE_OPENAI_API_KEY"):
        return AzureOpenAI(azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                           api_key=os.environ["AZURE_OPENAI_API_KEY"],
                           api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")), \
            os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
    if os.getenv("OPENAI_API_KEY"):
        return OpenAI(), os.getenv("OPENAI_MODEL", "gpt-4o")
    return None, "No AI key configured (set AZURE_OPENAI_* or OPENAI_API_KEY)."


def ai_available() -> tuple[bool, str]:
    c, info = _client()
    return (c is not None), info


def ai_advice(mix, master, reference, findings, profile_name, plugins, chain, notes) -> str:
    client, model = _client()
    if client is None:
        raise RuntimeError(model)
    prof = PROFILES[profile_name]
    payload = {
        "genre_profile": profile_name,
        "genre_targets": {k: v for k, v in prof.items() if k != "notes"},
        "genre_notes": prof["notes"],
        "preferred_plugins": plugins,
        "current_chain": chain or "not provided",
        "artist_notes": notes or "",
        "mix": mix, "master": master, "reference": reference,
        "rule_based_findings": findings,
    }
    resp = client.chat.completions.create(
        model=model, temperature=0.3,
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": json.dumps(payload, default=str)}])
    return resp.choices[0].message.content


def findings_markdown(findings: list, plugins: list) -> str:
    lines = []
    for f in findings:
        if f["severity"] == "ok":
            lines.append(f"- **OK - {f['title']}**: {f['detail']}")
            continue
        lines.append(f"### [{f['severity'].upper()}] {f['title']} ({f['stage']})")
        lines.append(f["detail"])
        if "FabFilter" in plugins:
            lines += [f"- FabFilter: {s}" for s in f["fabfilter"]]
        if "iZotope" in plugins:
            lines += [f"- iZotope: {s}" for s in f["izotope"]]
        if "Nectar" in plugins:
            lines += [f"- Nectar: {s}" for s in f.get("nectar", [])]
        lines.append("")
    return "\n".join(lines)


COMPARE_PROMPT = """You are a senior mixing and mastering engineer. The artist uploaded several
versions of the same song ({kind}s) and wants to know which is best and why. You receive, per
version: objective measurements, a 0-100 score with category sub-scores, and pros/cons.
Write concise Markdown:
1. "Winner" - which version and why, in 2-3 sentences (scores are a guide; explain trade-offs).
2. "Version by version" - one short paragraph each: what it does better/worse than the others.
If "match_to_reference" data is present, add "Closest to the reference" - which version and
   the 3-5 most important steps to get it closer, with exact settings.
3. "Best of all worlds" - how to combine the strengths into one final version, with exact
   starting settings - ALWAYS FabFilter first (Pro-Q 4, Pro-C 2, Pro-L 2, Pro-MB, Pro-DS, Saturn 2),
   then the equivalents for the other plugins the user selected: {plugins}.
4. "Phone + earbuds" - which version translates best to phones with earbuds (AirPods) and
   the key mobile-specific fixes (use the phone_earbuds data).
Never invent measurements. Remind them to compare by ear at matched loudness."""


def ai_compare(kind, versions, reference, profile_name, plugins, notes) -> str:
    client, model = _client()
    if client is None:
        raise RuntimeError(model)
    payload = {"genre_profile": profile_name, "genre_notes": PROFILES[profile_name]["notes"],
               "artist_notes": notes or "", "reference": reference, "versions": versions}
    resp = client.chat.completions.create(
        model=model, temperature=0.3,
        messages=[{"role": "system",
                   "content": COMPARE_PROMPT.format(kind=kind, plugins=", ".join(plugins) or "either")},
                  {"role": "user", "content": json.dumps(payload, default=str)}])
    return resp.choices[0].message.content


def looks_unlimited(a: dict) -> bool:
    """A 'master' that is quiet AND very dynamic is almost certainly an
    unlimited mix (e.g. limiter on the Control Room or bypassed at export)."""
    return a["integrated_lufs"] < -13.0 and a["plr_db"] >= 13.0


def unlimited_warning(a: dict) -> str:
    return (f"**{a['name']} looks like an unlimited mix, not a master.** It measures "
            f"{a['integrated_lufs']:.1f} LUFS with a PLR of {a['plr_db']:.1f} dB (a limited master is "
            f"usually around 7-10 dB). Was your limiter included in the export? Common causes in "
            f"Cubase: the limiter sits on the Control Room channel (it is never exported), the export "
            f"source is a group/stem instead of the Stereo Out, or the limiter was bypassed. Also "
            f"check you are reading the *Integrated* value on the loudness meter, not Short-term or "
            f"Momentary. To verify: import the exported WAV into an empty project and measure it.")
