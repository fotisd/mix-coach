"""How close is a mix/master to a reference track, and what to do - step by
step - to get closer. Everything is level-independent where it should be
(tonal balance compares spectrum SHAPE, not loudness)."""
from __future__ import annotations

import math

from analysis import BANDS
import nectar

BAND_INFO = {name: (lo, hi, desc) for lo, hi, name, desc in BANDS}
MIX_W = {"Tonal match": 60, "Width": 25, "Low-end focus": 15}
MASTER_W = {"Tonal match": 40, "Loudness": 20, "Punch (PLR)": 15, "Width": 15, "Low-end focus": 10}
# reference is a loudness-normalised streaming rip: its file level says nothing about the
# original master, so loudness is not compared; punch (PLR) survives normalisation.
MASTER_W_NORM = {"Tonal match": 45, "Punch (PLR)": 25, "Width": 18, "Low-end focus": 12}
CODEC_PLR_ALLOWANCE = 0.5   # lossy decoding adds ~0.5 dB of true-peak overs to a rip

LOSSY = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".webm")


def is_lossy(ref: dict) -> bool:
    return ref["name"].lower().endswith(LOSSY)


def looks_normalised(ref: dict) -> bool:
    """A lossy reference sitting around -14 LUFS is very likely a normalised streaming rip."""
    return is_lossy(ref) and -15.5 <= ref["integrated_lufs"] <= -12.5


def estimated_master_lufs(ref: dict, ceiling: float = -1.0) -> float:
    """Original master loudness estimated from the rip's punch: normalisation is a pure gain
    change, so PLR is preserved; a master peaking at about -1 dBTP sits at ceiling - PLR."""
    plr = max(ref["plr_db"] - CODEC_PLR_ALLOWANCE, 4.0)
    return round(ceiling - plr, 1)

# where to fix each band in the MIX (too much, not enough)
MIX_SOURCE = {
    "Sub": ("high-pass guitars/vocals/overheads at 80-120 Hz, or lower the kick's sub",
            "add sub to kick (+2-3 dB at 50-60 Hz) or saturate the bass for low harmonics"),
    "Bass": ("lower bass/kick, or sidechain the bass 1-3 dB from the kick",
             "raise bass guitar 1-2 dB or add 80-100 Hz on the kick"),
    "Warmth": ("cut 150-250 Hz on rhythm guitars and bass",
               "ease high-pass filters on guitars, +2 dB at 150-200 Hz on bass"),
    "Low-mids": ("cut 300-450 Hz on rhythm guitars, toms and room mics",
                 "add 300-400 Hz body to guitars and snare"),
    "Mids": ("broad 1-2 dB cut at 700-900 Hz on guitars",
             "bring back 600-900 Hz on rhythm guitars"),
    "Upper-mids": ("cut 1.5-2.5 kHz on guitars to make space",
                   "lift 1.5-2 kHz on lead vocal or guitars"),
    "Presence": ("tame 3-4 kHz on guitars/cymbals with dynamic EQ",
                 "lift snare crack and vocal presence at 3-4 kHz"),
    "Brilliance": ("de-ess the vocal (Pro-DS 5.5-9 kHz) and lower hats/overheads",
                   "lift overheads/hats or a 6-8 kHz shelf on the vocal"),
    "Air": ("soften 10 kHz+ shelves on vocal and overheads",
            "10-12 kHz high shelf on vocal and overheads"),
}


def _f(x: float) -> str:
    return f"{x:,.0f} Hz" if x < 1000 else f"{x / 1000:.1f} kHz".replace(".0 kHz", " kHz")


def band_diffs(v: dict, ref: dict) -> dict:
    """Per-band difference (version - reference) after removing the overall offset."""
    d = {b: v["band_levels"][b] - ref["band_levels"][b] for b in v["band_levels"]
         if v["band_levels"].get(b) is not None and ref["band_levels"].get(b) is not None}
    if not d:
        return {}
    off = sum(d.values()) / len(d)
    return {b: round(x - off, 2) for b, x in d.items()}


def _lin(diff: float, per_unit: float) -> float:
    return max(0.0, min(100.0, 100 - per_unit * abs(diff)))


def match_score(v: dict, ref: dict, kind: str, ref_normalised: bool = False) -> dict:
    d = band_diffs(v, ref)
    rms = math.sqrt(sum(x * x for x in d.values()) / len(d)) if d else 0.0
    cats = {"Tonal match": _lin(rms, 12)}
    dw = v["side_to_mid_db"] - ref["side_to_mid_db"]
    cats["Width"] = _lin(dw, 8)
    # low end only penalised when the version is WIDER below 120 Hz than the reference
    dl = v["low_side_to_mid_db"] - max(ref["low_side_to_mid_db"], -30)
    cats["Low-end focus"] = _lin(max(0.0, dl), 3)
    ref_plr = ref["plr_db"] - (CODEC_PLR_ALLOWANCE if is_lossy(ref) else 0.0)
    if kind == "master" and ref_normalised:
        cats["Punch (PLR)"] = _lin(v["plr_db"] - ref_plr, 12)
        w = MASTER_W_NORM
    elif kind == "master":
        cats["Loudness"] = _lin(v["integrated_lufs"] - ref["integrated_lufs"], 12)
        cats["Punch (PLR)"] = _lin(v["plr_db"] - ref_plr, 12)
        w = MASTER_W
    else:
        w = MIX_W
    total = sum(cats[k] * wt for k, wt in w.items()) / sum(w.values())
    biggest = sorted(d.items(), key=lambda kv: abs(kv[1]), reverse=True)
    big = [f"{b} {x:+.1f} dB" for b, x in biggest if abs(x) >= 1.5][:3]
    return {"total": round(total), "categories": {k: round(cats[k]) for k in w},
            "tonal_rms_db": round(rms, 2), "band_diffs": d,
            "biggest": ", ".join(big) if big else "tonal balance already very close",
            "d_lufs": round(float(v["integrated_lufs"] - ref["integrated_lufs"]), 1),
            "d_plr": round(float(v["plr_db"] - ref_plr), 1),
            "ref_normalised": ref_normalised,
            "ref_master_lufs_est": estimated_master_lufs(ref) if ref_normalised else None,
            "d_width": round(float(dw), 1)}


def match_label(total: int) -> str:
    return ("Very close" if total >= 90 else "Close" if total >= 75 else
            "Some way off" if total >= 55 else "Far from the reference")


def _eq_line(band: str, diff: float, kind: str):
    lo, hi, _ = BAND_INFO[band]
    cap = 4.0 if kind == "master" else 6.0
    gain = -math.copysign(min(cap, abs(diff)), diff)
    gain = round(gain * 2) / 2
    q = 0.8 if kind == "master" else 1.1
    if band == "Sub":
        ff = f"Pro-Q 4: Low Shelf 60 Hz, {gain:+.1f} dB, Q 0.7"
        iz = f"Ozone EQ: Low Shelf 60 Hz, {gain:+.1f} dB (Analog mode)"
    elif band == "Air":
        ff = f"Pro-Q 4: High Shelf 10 kHz, {gain:+.1f} dB, Q 0.7"
        iz = f"Ozone EQ: High Shelf 10 kHz, {gain:+.1f} dB (Analog mode)"
    else:
        fc = math.sqrt(lo * min(hi, 16000))
        ff = f"Pro-Q 4: Bell {_f(fc)}, {gain:+.1f} dB, Q {q}"
        iz = f"Ozone EQ: Bell {_f(fc)}, {gain:+.1f} dB, Q {q} (Analog mode)"
    return gain, ff, iz


def match_plan(v: dict, ref: dict, kind: str, m: dict | None = None, profile: str | None = None) -> list:
    """Ordered steps: each {title, why, fabfilter, izotope}."""
    m = m or match_score(v, ref, kind)
    steps = []
    from targets import PROFILES
    overrides = PROFILES.get(profile, {}).get("source_tips", {}) if profile else {}
    rn = ref["name"]

    # 1 - tonal balance (largest differences first)
    eq = [(b, x) for b, x in sorted(m["band_diffs"].items(), key=lambda kv: abs(kv[1]), reverse=True)
          if abs(x) >= 1.0]
    if eq:
        ff, iz, why, nx, ffv = [], [], [], [], []
        for b, x in eq:
            gain, f1, i1 = _eq_line(b, x, kind)
            ff.append(f1)
            iz.append(i1)
            nx += nectar.for_band(b, x > 0, kind)
            ffv += nectar.ff_for_band(b, x > 0, kind)
            line = f"{b}: {x:+.1f} dB vs reference"
            if kind == "mix":
                line += f" - best fixed at the source: {overrides.get(b, MIX_SOURCE[b])[0 if x > 0 else 1]}"
            why.append(line)
        where = ("on the mix bus as a guide, then move each cut/boost to the instrument listed"
                 if kind == "mix" else "first in the mastering chain")
        steps.append({"title": "Match the tonal balance",
                      "why": f"Overall tonal difference {m['tonal_rms_db']:.1f} dB RMS. Apply {where}:\n- "
                             + "\n- ".join(why),
                      "fabfilter": ff + ffv + ["Shortcut: Pro-Q 4 EQ Match - load the reference as the "
                                         "sidechain/reference, capture both, apply at 30-50% and "
                                         "smooth heavily; then fine-tune with the bands above."],
                      "izotope": iz + ["Shortcut: Ozone Match EQ - capture the reference and your track, "
                                       "Amount 30-50%, Smoothing high; then fine-tune."],
                      "nectar": nx})

    # 2 - low end
    dl = v["low_side_to_mid_db"] - max(ref["low_side_to_mid_db"], -30)
    if dl > 3:
        steps.append({"title": "Tighten the low end like the reference",
                      "why": f"Below 120 Hz your track has more stereo (side) energy than the reference "
                             f"({v['low_side_to_mid_db']:.0f} vs {ref['low_side_to_mid_db']:.0f} dB side/mid; "
                             f"lower = more mono). The reference keeps kick and bass centred.",
                      "fabfilter": ["Pro-Q 4: Side mode, Low Cut 12 dB/oct at 100-120 Hz"],
                      "izotope": ["Ozone Imager: band 1 split at 120 Hz, Width -100 (mono)"]})

    # 3 - width
    dw = m["d_width"]
    if abs(dw) >= 1.5:
        if dw < 0:
            t, why = "Widen the image", f"Your track is {abs(dw):.1f} dB narrower (side/mid) than the reference."
            ff = ["Pro-Q 4: Side mode High Shelf +1.5 to +2.5 dB at 3-4 kHz"]
            iz = ["Ozone Imager: Width +15 to +25 on bands above 1 kHz (keep band 1 mono)"]
            if kind == "mix":
                tip = (PROFILES.get(profile, {}).get("width_tip", ("", ""))[1] if profile else "") or \
                    "pan double-tracked rhythm guitars hard L/R (two real takes)"
                ff.insert(0, "Mix: " + tip)
                iz.insert(0, "Mix: " + tip)
        else:
            t, why = "Narrow the image", f"Your track is {dw:.1f} dB wider (side/mid) than the reference."
            ff = ["Pro-Q 4: Side mode Bell -1.5 to -2 dB, Q 0.7 at 1-2 kHz"]
            iz = ["Ozone Imager: Width -10 to -20 on the mid bands"]
            if kind == "mix":
                ff.insert(0, "Mix: bring wide elements (pads, stereo FX, guitars panned 100%) in to 70-80%")
                iz.insert(0, "Mix: bring wide elements (pads, stereo FX, guitars panned 100%) in to 70-80%")
        steps.append({"title": t, "why": why, "fabfilter": ff, "izotope": iz})

    # 4 - dynamics & loudness
    if kind == "master":
        dp, dlufs = m["d_plr"], m["d_lufs"]
        if dp > 1.5:
            steps.append({"title": "Add density to match the reference's punch",
                          "why": f"Your PLR is {dp:.1f} dB higher than the reference ({v['plr_db']:.1f} vs "
                                 f"{ref['plr_db']:.1f} dB): the reference is more compressed/denser.",
                          "fabfilter": ["Pro-C 2: Style 'Bus', Ratio 2:1, Attack 30 ms, Release Auto, "
                                        f"Knee 12 dB, {min(3.0, dp / 2):.1f} dB gain reduction",
                                        "Saturn 2: 'Gentle Saturation' (Tape), Mix 20-30%"],
                          "izotope": ["Ozone Dynamics: Ratio 2:1, Attack 30 ms, Release 150 ms, "
                                      f"{min(3.0, dp / 2):.1f} dB GR",
                                      "Ozone Exciter: 'Tape', Mix 20%"]})
        elif dp < -1.5:
            steps.append({"title": "Back off limiting to match the reference's punch",
                          "why": f"Your PLR is {abs(dp):.1f} dB lower than the reference: your master is "
                                 f"more squashed.",
                          "fabfilter": ["Pro-L 2: reduce Gain, Style 'Dynamic', Release 60-120 ms; "
                                        "move some gain to Pro-C 2 'Bus' 2:1 (1-2 dB GR)"],
                          "izotope": ["Ozone Maximizer: raise Threshold, Transient Emphasis 20-30%"]})
        if m.get("ref_normalised"):
            est = m["ref_master_lufs_est"]
            gap = v["integrated_lufs"] - est
            steps.append({"title": "Loudness: match the punch, not the file level",
                          "why": f"The reference is a loudness-normalised rip ({ref['integrated_lufs']:.1f} LUFS "
                                 f"as a file), so its level is not its real master level. Normalisation doesn't "
                                 f"change punch: its PLR of {ref['plr_db'] - CODEC_PLR_ALLOWANCE:.1f} dB suggests the "
                                 f"original master was roughly {est:.0f} LUFS (+/- 1-2 dB). Yours is "
                                 f"{v['integrated_lufs']:.1f} LUFS ({gap:+.1f} dB vs that estimate). On Spotify/YouTube "
                                 f"both play at about -14 LUFS, so what you'll hear is the PLR difference above.",
                          "fabfilter": [f"Pro-L 2: aim for about {est:.0f} LUFS only if it keeps your PLR close to the "
                                        "reference's; use Pro-L 2's loudness meter (Integrated) and compare with "
                                        "the reference turned up/down to the same level"],
                          "izotope": ["Ozone Maximizer: use Gain Match / Reference level-match so you compare at "
                                      "equal loudness, then set the Threshold for the punch you want"]})
        elif abs(dlufs) >= 0.5:
            verb = "raise" if dlufs < 0 else "lower"
            steps.append({"title": f"Match loudness ({verb} by {abs(dlufs):.1f} dB)",
                          "why": f"Your master is {v['integrated_lufs']:.1f} LUFS, the reference "
                                 f"{ref['integrated_lufs']:.1f} LUFS. Do this LAST, after the steps above.",
                          "fabfilter": [f"Pro-L 2: Gain {-dlufs:+.1f} dB, Style 'Modern', True Peak ON, "
                                        "Oversampling 4x, Output -1.0 dBTP"],
                          "izotope": [f"Ozone Maximizer: Threshold {dlufs:+.1f} dB (IRC IV), True Peak ON, "
                                      "Ceiling -1.0 dB"]})
    else:
        steps.append({"title": "Loudness: leave it for mastering",
                      "why": f"The reference is a finished master ({ref['integrated_lufs']:.1f} LUFS, "
                             f"PLR {ref['plr_db']:.1f} dB). Your mix should stay more dynamic "
                             f"(PLR 12+ dB, peaks -6 to -3 dBTP); match loudness in mastering. "
                             f"When comparing by ear, turn the reference DOWN to your mix's level.",
                      "fabfilter": ["Compare level-matched: put a utility/Pro-Q 4 output gain on the "
                                    f"reference track at about {v['integrated_lufs'] - ref['integrated_lufs']:+.1f} dB"],
                      "izotope": ["Ozone: use the Reference panel with Level Match ON"]})

    steps.append({"title": "Check by ear",
                  "why": "Loop the chorus of both tracks level-matched, switch every few seconds, "
                         "and re-run Mix Coach after each change to see the match score move.",
                  "fabfilter": [], "izotope": []})
    return steps


def plan_markdown(steps: list, plugins: list) -> str:
    out = []
    for i, s in enumerate(steps, 1):
        out.append(f"**Step {i}: {s['title']}**  \n{s['why']}")
        if "FabFilter" in plugins and s["fabfilter"]:
            out += [f"- FabFilter: {x}" for x in s["fabfilter"]]
        if "iZotope" in plugins and s["izotope"]:
            out += [f"- iZotope: {x}" for x in s["izotope"]]
        if "Nectar" in plugins and s.get("nectar"):
            out += [f"- Nectar (vocal): {x}" for x in s["nectar"]]
        out.append("")
    return "\n".join(out)
