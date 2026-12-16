"""
Audio analysis engine for Mix Coach.

Implements ITU-R BS.1770-4 / EBU R128 loudness (integrated, short-term,
momentary, loudness range), true peak (4x oversampling), dynamics,
1/3-octave spectral balance and stereo-image measurements.
Only numpy + scipy are required (soundfile is used for decoding if present).
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field, asdict

import numpy as np
from scipy import signal

# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
MAX_SECONDS = 12 * 60  # safety cap for very long uploads


def load_audio(src) -> tuple[np.ndarray, int]:
    """Return (samples[n, ch] float64 in -1..1, sample_rate). Accepts a path,
    bytes or a file-like object. WAV/AIFF/FLAC/MP3/OGG via soundfile; WAV
    fallback via scipy."""
    if isinstance(src, (bytes, bytearray)):
        src = io.BytesIO(src)
    try:
        import soundfile as sf  # type: ignore
        data, sr = sf.read(src, dtype="float64", always_2d=True)
    except ImportError:
        from scipy.io import wavfile
        if hasattr(src, "seek"):
            src.seek(0)
        sr, data = wavfile.read(src)
        if data.dtype.kind == "i":
            data = data.astype(np.float64) / float(np.iinfo(data.dtype).max + 1)
        elif data.dtype.kind == "u":
            data = (data.astype(np.float64) - 128.0) / 128.0
        else:
            data = data.astype(np.float64)
        if data.ndim == 1:
            data = data[:, None]
    if data.shape[1] > 2:          # down-mix surround to stereo (L/R only)
        data = data[:, :2]
    data = data[: int(MAX_SECONDS * sr)]
    return data, int(sr)


# --------------------------------------------------------------------------
# BS.1770 K-weighting (coefficients derived for any sample rate)
# --------------------------------------------------------------------------
def _k_weighting(sr: int):
    """Pre-filter + RLB filter per BS.1770 (libebur128 formulation)."""
    # Stage 1: high-shelf (head effects)
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = np.tan(np.pi * f0 / sr)
    Vh = 10 ** (G / 20.0)
    Vb = Vh ** 0.4996667741545416
    a0 = 1.0 + K / Q + K * K
    b = np.array([(Vh + Vb * K / Q + K * K) / a0, 2.0 * (K * K - Vh) / a0,
                  (Vh - Vb * K / Q + K * K) / a0])
    a = np.array([1.0, 2.0 * (K * K - 1.0) / a0, (1.0 - K / Q + K * K) / a0])
    shelf = (b, a)
    # Stage 2: RLB high-pass
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = np.tan(np.pi * f0 / sr)
    a0 = 1.0 + K / Q + K * K
    hp = (np.array([1.0, -2.0, 1.0]),
          np.array([1.0, 2.0 * (K * K - 1.0) / a0, (1.0 - K / Q + K * K) / a0]))
    return shelf, hp


def _k_filter(x: np.ndarray, sr: int) -> np.ndarray:
    (b1, a1), (b2, a2) = _k_weighting(sr)
    y = signal.lfilter(b1, a1, x, axis=0)
    return signal.lfilter(b2, a2, y, axis=0)


def _block_loudness(kx: np.ndarray, sr: int, win_s: float, hop_s: float) -> np.ndarray:
    """Loudness (LUFS) of overlapping blocks of K-weighted audio."""
    win, hop = int(round(win_s * sr)), int(round(hop_s * sr))
    if kx.shape[0] < win:
        win = kx.shape[0]
    sq = np.concatenate([np.zeros((1, kx.shape[1])), np.cumsum(kx ** 2, axis=0)])
    starts = np.arange(0, kx.shape[0] - win + 1, hop)
    ms = (sq[starts + win] - sq[starts]) / win          # mean square per channel
    z = ms.sum(axis=1)                                   # L/R weights = 1.0
    with np.errstate(divide="ignore"):
        return -0.691 + 10 * np.log10(np.maximum(z, 1e-20))


def integrated_loudness(kx: np.ndarray, sr: int) -> float:
    lk = _block_loudness(kx, sr, 0.4, 0.1)
    lk = lk[lk > -70.0]
    if lk.size == 0:
        return -70.0
    rel = 10 * np.log10(np.mean(10 ** (lk / 10))) - 10.0
    lk = lk[lk > rel]
    return float(10 * np.log10(np.mean(10 ** (lk / 10))))


def loudness_range(st: np.ndarray) -> float:
    st = st[st > -70.0]
    if st.size < 2:
        return 0.0
    rel = 10 * np.log10(np.mean(10 ** (st / 10))) - 20.0
    st = st[st > rel]
    if st.size < 2:
        return 0.0
    return float(np.percentile(st, 95) - np.percentile(st, 10))


def true_peak_dbtp(x: np.ndarray, oversample: int = 4) -> float:
    """4x oversampled true peak, processed in chunks to keep memory low.
    Only the centre of each padded chunk is measured, so chunk edges do not
    create false overs."""
    peak = 0.0
    chunk, pad = 1 << 18, 256
    n = x.shape[0]
    for start in range(0, n, chunk):
        stop = min(n, start + chunk)
        s0, s1 = max(0, start - pad), min(n, stop + pad)
        up = signal.resample_poly(x[s0:s1], oversample, 1, axis=0)
        a, b = (start - s0) * oversample, (stop - s0) * oversample
        peak = max(peak, float(np.max(np.abs(up[a:b]))))
    return 20 * np.log10(max(peak, 1e-12))


def _db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-12)))


# --------------------------------------------------------------------------
# Spectral balance (1/3-octave)
# --------------------------------------------------------------------------
THIRD_OCT = np.array([25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315,
                      400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150,
                      4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000], float)

# Named bands used for feedback (low, high, label, description)
BANDS = [
    (20, 60, "Sub", "sub-bass: kick weight and bass fundamentals"),
    (60, 120, "Bass", "kick punch and bass body"),
    (120, 250, "Warmth", "low-end warmth, bass guitar harmonics, snare body"),
    (250, 500, "Low-mids", "the 'mud' / boxiness zone (guitars, toms, vocals)"),
    (500, 1000, "Mids", "body of guitars, vocals and snare"),
    (1000, 2500, "Upper-mids", "guitar bite, vocal intelligibility"),
    (2500, 5000, "Presence", "attack, edge and potential harshness"),
    (5000, 10000, "Brilliance", "cymbals, sibilance, crispness"),
    (10000, 20000, "Air", "sheen and openness"),
]


def third_octave_levels(mono: np.ndarray, sr: int) -> dict:
    nper = 16384 if sr > 50000 else 8192
    f, pxx = signal.welch(mono, sr, nperseg=min(nper, len(mono)), scaling="spectrum",
                          average="mean")
    levels = []
    for fc in THIRD_OCT:
        lo, hi = fc / 2 ** (1 / 6), fc * 2 ** (1 / 6)
        m = (f >= lo) & (f < hi)
        p = pxx[m].sum() if m.any() and hi < sr / 2 else np.nan
        levels.append(10 * np.log10(p) if p and p > 0 else np.nan)
    return {"freqs": THIRD_OCT.tolist(), "levels_db": levels}


def band_levels(third: dict) -> dict:
    """Average 1/3-octave level per named band, relative to the mean of
    40 Hz-16 kHz (so the result is loudness-independent)."""
    f = np.array(third["freqs"])
    lv = np.array(third["levels_db"], dtype=float)
    ref_mask = (f >= 40) & (f <= 16000) & np.isfinite(lv)
    ref = np.nanmean(lv[ref_mask])
    out = {}
    for lo, hi, name, _ in BANDS:
        m = (f >= lo) & (f < hi) & np.isfinite(lv)
        out[name] = float(10 * np.log10(np.mean(10 ** (lv[m] / 10))) - ref) if m.any() else None
    return out


# --------------------------------------------------------------------------
# Main analysis
# --------------------------------------------------------------------------
@dataclass
class Analysis:
    name: str
    sample_rate: int
    channels: int
    duration_s: float
    integrated_lufs: float
    max_short_term_lufs: float
    max_momentary_lufs: float
    loudness_range_lu: float
    true_peak_dbtp: float
    sample_peak_dbfs: float
    rms_dbfs: float
    crest_factor_db: float
    plr_db: float                 # peak-to-loudness ratio (TP - integrated)
    clipped_runs: int             # runs of >=3 consecutive samples at full scale
    dc_offset_db: float
    stereo_correlation: float
    side_to_mid_db: float         # overall width indicator
    low_side_to_mid_db: float     # width below 120 Hz (should be very low)
    mono_loudness_drop_lu: float
    band_levels: dict = field(default_factory=dict)
    third_octave: dict = field(default_factory=dict)
    short_term_curve: list = field(default_factory=list)

    def to_dict(self, compact: bool = False) -> dict:
        d = asdict(self)
        if compact:
            d.pop("third_octave", None)
            d.pop("short_term_curve", None)
        return d


def analyze(src, name: str = "track") -> Analysis:
    x, sr = load_audio(src)
    if x.shape[0] < sr:  # < 1 second
        raise ValueError(f"{name}: file is too short to analyse (need at least 1 s).")
    ch = x.shape[1]
    st_x = x if ch == 2 else np.repeat(x, 2, axis=1)  # treat mono as dual-mono for stereo stats

    kx = _k_filter(x, sr)
    integ = integrated_loudness(kx, sr)
    st = _block_loudness(kx, sr, 3.0, 0.1)
    mom = _block_loudness(kx, sr, 0.4, 0.1)
    lra = loudness_range(st)

    tp = true_peak_dbtp(x)
    sp = _db(float(np.max(np.abs(x))))
    rms = _db(float(np.sqrt(np.mean(x ** 2))))

    # clipping: runs of >=3 consecutive samples within 0.01 dB of the max at >= -0.1 dBFS
    clip_runs = 0
    thr = 10 ** (-0.1 / 20)
    for c in range(ch):
        hot = np.abs(x[:, c]) >= thr
        if hot.any():
            d = np.diff(np.concatenate([[0], hot.astype(int), [0]]))
            starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
            clip_runs += int(np.sum((ends - starts) >= 3))

    dc = _db(float(np.max(np.abs(np.mean(x, axis=0)))))

    L, R = st_x[:, 0], st_x[:, 1]
    mid, side = (L + R) / 2, (L - R) / 2
    denom = np.sqrt(np.sum(L ** 2) * np.sum(R ** 2))
    corr = float(np.sum(L * R) / denom) if denom > 0 else 1.0
    e_mid, e_side = np.mean(mid ** 2), np.mean(side ** 2)
    s2m = 10 * np.log10(max(e_side, 1e-20) / max(e_mid, 1e-20))
    sos = signal.butter(4, 120, "low", fs=sr, output="sos")
    lm, ls = signal.sosfilt(sos, mid), signal.sosfilt(sos, side)
    low_s2m = 10 * np.log10(max(np.mean(ls ** 2), 1e-20) / max(np.mean(lm ** 2), 1e-20))

    # mono fold-down loudness drop
    mono = np.column_stack([mid, mid])
    mono_l = integrated_loudness(_k_filter(mono, sr), sr)
    integ_st = integrated_loudness(_k_filter(st_x, sr), sr) if ch == 1 else integ
    mono_drop = float(integ_st - mono_l)

    third = third_octave_levels(mid, sr)
    bands = band_levels(third)

    # short-term curve, decimated to 1 value per second, for charting
    curve = st[::10].round(2).tolist()

    return Analysis(
        name=name, sample_rate=sr, channels=ch, duration_s=round(x.shape[0] / sr, 2),
        integrated_lufs=round(integ, 2),
        max_short_term_lufs=round(float(np.max(st)), 2),
        max_momentary_lufs=round(float(np.max(mom)), 2),
        loudness_range_lu=round(lra, 2),
        true_peak_dbtp=round(tp, 2), sample_peak_dbfs=round(sp, 2), rms_dbfs=round(rms, 2),
        crest_factor_db=round(sp - rms, 2), plr_db=round(tp - integ, 2),
        clipped_runs=clip_runs, dc_offset_db=round(dc, 1),
        stereo_correlation=round(corr, 3), side_to_mid_db=round(float(s2m), 2),
        low_side_to_mid_db=round(float(low_s2m), 2), mono_loudness_drop_lu=round(mono_drop, 2),
        band_levels={k: (round(v, 2) if v is not None else None) for k, v in bands.items()},
        third_octave=third, short_term_curve=curve,
    )
