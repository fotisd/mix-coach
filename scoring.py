"""Scores a mix or a master out of 100, with per-category sub-scores, pros
and cons. Used to rank several versions of the same song.

Mixes are NOT rewarded for loudness (a good pre-master has headroom and
dynamics); masters are judged on loudness, peaks, dynamics, tone and stereo.
"""
from __future__ import annotations

from targets import BAND_TOLERANCE, PROFILES

MASTER_WEIGHTS = {"Loudness": 20, "Peaks": 20, "Dynamics": 20, "Tonal balance": 25, "Stereo": 15}
MIX_WEIGHTS = {"Headroom": 20, "Dynamics": 20, "Tonal balance": 35, "Stereo": 20, "Technical": 5}


def _clip(x: float) -> float:
    return max(0.0, min(100.0, x))


def tonal_deviation(a: dict, targets: dict) -> tuple[float, dict]:
    """Return (sum of dB outside tolerance, per-band signed deviation) after
    removing the overall offset, so only the SHAPE of the spectrum counts."""
    devs = {b: a["band_levels"][b] - t for b, t in targets.items()
            if a["band_levels"].get(b) is not None and t is not None}
    if not devs:
        return 0.0, {}
    off = sum(devs.values()) / len(devs)
    devs = {b: d - off for b, d in devs.items()}
    excess = sum(max(0.0, abs(d) - BAND_TOLERANCE[b]) for b, d in devs.items())
    return excess, devs


def _tonal(a, targets, against):
    excess, devs = tonal_deviation(a, targets)
    score = _clip(100 - 5 * excess)
    worst = sorted(((abs(d) - BAND_TOLERANCE[b], b, d) for b, d in devs.items()), reverse=True)
    issues = [f"{'too much' if d > 0 else 'not enough'} {b.lower()} ({d:+.1f} dB)"
              for over, b, d in worst if over > 0][:3]
    if issues:
        note = "vs " + against + ": " + ", ".join(issues)
    else:
        note = f"close to {against} in every band"
    return score, note, not issues


def _stereo(a, prof):
    lo, hi = prof["side_to_mid"]
    s2m, low, corr = a["side_to_mid_db"], a["low_side_to_mid_db"], a["stereo_correlation"]
    score, notes = 100.0, []
    if low > -18:
        score -= min(40, 5 * (low + 18) + 10)
        notes.append(f"low end not mono enough ({low:.0f} dB side below 120 Hz)")
    if s2m < lo:
        score -= min(35, 6 * (lo - s2m))
        notes.append(f"narrow image ({s2m:.1f} dB side/mid)")
    elif s2m > hi:
        score -= min(35, 6 * (s2m - hi))
        notes.append(f"very wide image ({s2m:.1f} dB side/mid)")
    if corr < 0:
        score -= 50
        notes.append(f"phase problems (correlation {corr:.2f})")
    elif corr < 0.2:
        score -= 30
        notes.append(f"mono-compatibility risk (correlation {corr:.2f})")
    return _clip(score), ("; ".join(notes) if notes else
                          f"healthy width ({s2m:.1f} dB side/mid) and mono low end"), not notes


def _clip_penalty(runs: int) -> float:
    return 0 if runs == 0 else min(50, 10 + runs / 50)


def score_master(a: dict, profile: str, ref: dict | None = None) -> dict:
    prof = PROFILES[profile]
    lo, hi = prof["master_lufs"]
    L, tp, plr = a["integrated_lufs"], a["true_peak_dbtp"], a["plr_db"]
    cats = {}
    if L < lo:
        cats["Loudness"] = (_clip(100 - 15 * (lo - L)), f"{L:.1f} LUFS: {lo - L:.1f} dB quieter than the genre range", False)
    elif L > hi:
        cats["Loudness"] = (_clip(100 - 15 * (L - hi)), f"{L:.1f} LUFS: {L - hi:.1f} dB louder than needed", False)
    else:
        cats["Loudness"] = (100.0, f"{L:.1f} LUFS: on target ({lo:.0f} to {hi:.0f})", True)
    ceil = prof["master_tp_max"]
    s = 100 - (25 * (tp - ceil) if tp > ceil else 0) - _clip_penalty(a["clipped_runs"])
    note = f"true peak {tp:+.1f} dBTP" + (" (over the -1 dBTP ceiling)" if tp > ceil else " (safe)")
    if a["clipped_runs"]:
        note += f", {a['clipped_runs']} clipped runs"
    cats["Peaks"] = (_clip(s), note, tp <= ceil and not a["clipped_runs"])
    need = prof["min_plr"]
    cats["Dynamics"] = (_clip(100 - 15 * max(0.0, need + 1 - plr)),
                        f"PLR {plr:.1f} dB" + (" (over-limited)" if plr < need else
                                               " (punchy)" if plr >= need + 1 else " (borderline)"),
                        plr >= need + 1)
    targets = ref["band_levels"] if ref else prof["bands"]
    cats["Tonal balance"] = _tonal(a, targets, f"reference '{ref['name']}'" if ref else "genre target")
    cats["Stereo"] = _stereo(a, prof)
    return _finish(cats, MASTER_WEIGHTS)


def score_mix(a: dict, profile: str, ref: dict | None = None) -> dict:
    prof = PROFILES[profile]
    plo, phi = prof["mix_peak"]
    tp, plr = a["true_peak_dbtp"], a["plr_db"]
    cats = {}
    if tp > phi:
        s, note, ok = 100 - 20 * (tp - phi), f"peaks {tp:+.1f} dBTP: too hot for mastering", False
    elif tp < plo - 3:
        s, note, ok = 100 - 5 * (plo - 3 - tp), f"peaks {tp:+.1f} dBTP: quite low (fine, but wastes resolution)", False
    else:
        s, note, ok = 100, f"peaks {tp:+.1f} dBTP: good headroom", True
    s -= _clip_penalty(a["clipped_runs"])
    cats["Headroom"] = (_clip(s), note + (f", {a['clipped_runs']} clipped runs" if a["clipped_runs"] else ""),
                        ok and not a["clipped_runs"])
    cats["Dynamics"] = (_clip(100 - 12 * max(0.0, 12 - plr)),
                        f"PLR {plr:.1f} dB" + (" (already squashed - remove bus limiting)" if plr < 10
                                               else " (slightly compressed)" if plr < 12 else " (open, master-ready)"),
                        plr >= 12)
    targets = ref["band_levels"] if ref else prof["bands"]
    cats["Tonal balance"] = _tonal(a, targets, f"reference '{ref['name']}'" if ref else "genre target")
    cats["Stereo"] = _stereo(a, prof)
    tech = 100.0 - (30 if a["dc_offset_db"] > -50 else 0)
    cats["Technical"] = (tech, "DC offset present" if tech < 100 else "clean (no DC offset)", tech == 100)
    return _finish(cats, MIX_WEIGHTS)


def _finish(cats: dict, weights: dict) -> dict:
    total = sum(cats[k][0] * w for k, w in weights.items()) / sum(weights.values())
    pros = [f"{k}: {n}" for k, (s, n, ok) in cats.items() if ok]
    cons = [f"{k}: {n}" for k, (s, n, ok) in sorted(cats.items(), key=lambda kv: kv[1][0]) if not ok]
    return {"total": round(total), "categories": {k: round(v[0]) for k, v in cats.items()},
            "notes": {k: v[1] for k, v in cats.items()}, "pros": pros, "cons": cons}


def grade(total: int) -> str:
    return ("Excellent" if total >= 90 else "Good" if total >= 75 else
            "Needs work" if total >= 55 else "Major issues")
