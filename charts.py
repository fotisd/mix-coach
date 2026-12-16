"""Matplotlib charts for Mix Coach (dark theme)."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COLORS = {"mix": "#4FC3F7", "master": "#FFB74D", "reference": "#81C784", "target": "#BDBDBD"}


def _style(ax, fig):
    fig.patch.set_facecolor("#0E1117")
    ax.set_facecolor("#0E1117")
    for s in ax.spines.values():
        s.set_color("#444")
    ax.tick_params(colors="#DDD")
    ax.yaxis.label.set_color("#DDD")
    ax.xaxis.label.set_color("#DDD")
    ax.title.set_color("#FFF")
    ax.grid(alpha=0.15)


def tonal_balance(tracks: dict, target: dict | None, target_label: str):
    """Grouped bars: band level (dB vs 40 Hz-16 kHz mean) per track + target line."""
    bands = list(next(iter(tracks.values()))["band_levels"].keys())
    x = np.arange(len(bands))
    fig, ax = plt.subplots(figsize=(10, 4))
    n = len(tracks)
    w = 0.8 / max(n, 1)
    for i, (key, a) in enumerate(tracks.items()):
        vals = [a["band_levels"].get(b) or 0 for b in bands]
        ax.bar(x + (i - (n - 1) / 2) * w, vals, w, label=a["name"], color=COLORS.get(key, None),
               alpha=0.9)
    if target:
        ax.plot(x, [target.get(b, np.nan) for b in bands], "o--", color=COLORS["target"],
                label=target_label, lw=2)
    ax.set_xticks(x, bands, rotation=0)
    ax.set_ylabel("dB (relative)")
    ax.set_title("Tonal balance by band")
    ax.axhline(0, color="#666", lw=0.8)
    leg = ax.legend(facecolor="#1E222A", edgecolor="#444", labelcolor="#DDD", fontsize=8)
    _style(ax, fig)
    fig.tight_layout()
    return fig


def spectrum(tracks: dict):
    """1/3-octave spectra, each normalised to its own 40 Hz-16 kHz mean."""
    fig, ax = plt.subplots(figsize=(10, 4))
    for key, a in tracks.items():
        f = np.array(a["third_octave"]["freqs"])
        lv = np.array(a["third_octave"]["levels_db"], dtype=float)
        m = (f >= 40) & (f <= 16000) & np.isfinite(lv)
        ax.semilogx(f, lv - np.nanmean(lv[m]), "-o", ms=3, label=a["name"],
                    color=COLORS.get(key, None))
    ax.set_xlim(20, 20000)
    ax.set_xticks([30, 60, 120, 250, 500, 1000, 2500, 5000, 10000, 16000])
    ax.set_xticklabels(["30", "60", "120", "250", "500", "1k", "2.5k", "5k", "10k", "16k"])
    ax.set_xlabel("Hz")
    ax.set_ylabel("dB (relative)")
    ax.set_title("1/3-octave spectrum (level-matched)")
    ax.legend(facecolor="#1E222A", edgecolor="#444", labelcolor="#DDD", fontsize=8)
    _style(ax, fig)
    fig.tight_layout()
    return fig


def loudness_over_time(tracks: dict, target_range: tuple | None = None):
    fig, ax = plt.subplots(figsize=(10, 3))
    for key, a in tracks.items():
        c = a["short_term_curve"]
        ax.plot(np.arange(len(c)), c, label=a["name"], color=COLORS.get(key, None), lw=1.5)
    if target_range:
        ax.axhspan(target_range[0], target_range[1], color="#FFB74D", alpha=0.1,
                   label="Genre master target")
    ax.set_xlabel("seconds")
    ax.set_ylabel("Short-term LUFS")
    ax.set_title("Loudness over time")
    ax.legend(facecolor="#1E222A", edgecolor="#444", labelcolor="#DDD", fontsize=8)
    _style(ax, fig)
    fig.tight_layout()
    return fig
