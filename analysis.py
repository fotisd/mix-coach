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
        data, sr = sf.read(src, dtype="float32", always_2d=True)
    except ImportError:
        from scipy.io import wavfile
        if hasattr(src, "seek"):
            src.seek(0)
        sr, data = wavfile.read(src)
        if data.dtype.kind == "i":
            data = data.astype(np.float32) / np.float32(np.iinfo(data.dtype).max + 1)
        elif data.dtype.kind == "u":
            data = (data.astype(np.float32) - 128.0) / np.float32(128.0)
        else:
            data = data.astype(np.float32, copy=False)
        if data.ndim == 1:
            data = data[:, None]
    if data.shape[1] > 2:          # down-mix surround to stereo (L/R only)
        data = data[:, :2]
    data = np.ascontiguousarray(data[: int(MAX_SECONDS * sr)], dtype=np.float32)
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
    chunk, pad = 1 << 16, 256
    n = x.shape[0]
    for start in range(0, n, chunk):
        stop = min(n, start + chunk)
        s0, s1 = max(0, start - pad), min(n, stop + pad)
        up = signal.resample_poly(x[s0:s1].astype(np.float64), oversample, 1, axis=0)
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
    nper = min(nper, len(mono))
    # Welch average computed over ~1M-sample blocks to keep memory low
    block = max(nper * 64, 1 << 20)
    acc, segs, f = None, 0, None
    for i in range(0, len(mono), block - nper // 2):
        seg = mono[i:i + block]
        if len(seg) < nper:
            break
        f, p = signal.welch(seg.astype(np.float64), sr, nperseg=nper, scaling="spectrum",
                            average="mean")
        k = 1 + (len(seg) - nper) // (nper // 2)
        acc = p * k if acc is None else acc + p * k
        segs += k
    pxx = acc / segs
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


# ---------------------------------------------------------------- lean helpers
CHUNK = 1 << 20  # samples per chunk for running sums


def _k_sos(sr: int):
    (b1, a1), (b2, a2) = _k_weighting(sr)
    return np.vstack([np.concatenate([b1, a1]), np.concatenate([b2, a2])])


def _hop_energy(ch: np.ndarray, sos, hop: int) -> np.ndarray:
    """K-weight one channel in float64 chunks (filter state carried over) and
    return the sum of squares per 100 ms hop. Memory stays small."""
    zi = np.zeros((sos.shape[0], 2))
    m = len(ch) // hop
    out = np.empty(m)
    step = hop * max(1, CHUNK // hop)
    pos = 0
    for i in range(0, m * hop, step):
        seg = ch[i:min(i + step, m * hop)].astype(np.float64)
        k, zi = signal.sosfilt(sos, seg, zi=zi)
        h = len(k) // hop
        out[pos:pos + h] = np.einsum("ij,ij->i", k.reshape(h, hop), k.reshape(h, hop))
        pos += h
    return out


def _filtered_energy(ch: np.ndarray, sos) -> float:
    """Total energy of a filtered channel, processed in chunks."""
    zi = np.zeros((sos.shape[0], 2))
    tot = 0.0
    for i in range(0, len(ch), CHUNK):
        k, zi = signal.sosfilt(sos, ch[i:i + CHUNK].astype(np.float64), zi=zi)
        tot += float(k @ k)
    return tot


def _blocks(e_sum: np.ndarray, hops_per_block: int, hop: int, gain_db: float = 0.0) -> np.ndarray:
    """Overlapping block loudness from per-hop energies (summed over channels)."""
    if len(e_sum) < hops_per_block:
        hops_per_block = max(1, len(e_sum))
    c = np.concatenate([[0.0], np.cumsum(e_sum)])
    z = (c[hops_per_block:] - c[:-hops_per_block]) / (hops_per_block * hop)
    with np.errstate(divide="ignore"):
        return -0.691 + 10 * np.log10(np.maximum(z, 1e-20)) + gain_db


def _gated(lk: np.ndarray) -> float:
    lk = lk[lk > -70.0]
    if lk.size == 0:
        return -70.0
    rel = 10 * np.log10(np.mean(10 ** (lk / 10))) - 10.0
    lk = lk[lk > rel]
    return float(10 * np.log10(np.mean(10 ** (lk / 10))))


def _chunked_sums(L: np.ndarray, R: np.ndarray):
    sll = srr = slr = 0.0
    for i in range(0, len(L), CHUNK):
        a = L[i:i + CHUNK].astype(np.float64)
        b = R[i:i + CHUNK].astype(np.float64)
        sll += float(a @ a)
        srr += float(b @ b)
        slr += float(a @ b)
    return sll, srr, slr


def analyze(src, name: str = "track") -> Analysis:
    x, sr = load_audio(src)
    if x.shape[0] < sr:  # < 1 second
        raise ValueError(f"{name}: file is too short to analyse (need at least 1 s).")
    ch = x.shape[1]
    n = x.shape[0]
    hop = int(round(0.1 * sr))
    sos = _k_sos(sr)

    # --- loudness (BS.1770): per-hop K-weighted energies, channel by channel
    e = sum(_hop_energy(x[:, c], sos, hop) for c in range(ch))
    mom = _blocks(e, 4, hop)
    st = _blocks(e, 30, hop)
    integ = _gated(mom)
    lra = loudness_range(st)

    # --- peaks
    tp = true_peak_dbtp(x)
    sp = _db(max(float(np.max(np.abs(x[i:i + CHUNK]))) for i in range(0, n, CHUNK)))
    ms_total = sum(float(np.dot(x[i:i + CHUNK, c].astype(np.float64), x[i:i + CHUNK, c].astype(np.float64)))
                   for c in range(ch) for i in range(0, n, CHUNK))
    rms = _db(float(np.sqrt(ms_total / (n * ch))))

    clip_runs = 0
    thr = np.float32(10 ** (-0.1 / 20))
    for c in range(ch):
        run = 0
        for i in range(0, n, CHUNK):
            hot = np.abs(x[i:i + CHUNK, c]) >= thr
            if not hot.any():
                if run >= 3:
                    clip_runs += 1
                run = 0
                continue
            d = np.diff(np.concatenate([[0], hot.astype(np.int8), [0]]))
            starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
            lens = ends - starts
            if run and starts[0] == 0:      # continue a run from the previous chunk
                lens[0] += run
            elif run >= 3:
                clip_runs += 1
            run = int(lens[-1]) if ends[-1] == len(hot) else 0
            closed = lens[:-1] if run else lens
            clip_runs += int(np.sum(closed >= 3))
        if run >= 3:
            clip_runs += 1
    dc = _db(float(np.max(np.abs(x.mean(axis=0, dtype=np.float64)))))

    # --- stereo
    L = x[:, 0]
    R = x[:, 1] if ch == 2 else x[:, 0]
    sll, srr, slr = _chunked_sums(L, R)
    corr = float(slr / np.sqrt(sll * srr)) if sll > 0 and srr > 0 else 1.0
    e_mid = (sll + srr + 2 * slr) / 4 / n
    e_side = (sll + srr - 2 * slr) / 4 / n
    s2m = 10 * np.log10(max(e_side, 1e-20) / max(e_mid, 1e-20))
    mid = ((L + R) * np.float32(0.5)).astype(np.float32, copy=False)
    side = ((L - R) * np.float32(0.5)).astype(np.float32, copy=False)
    lp = signal.butter(4, 120, "low", fs=sr, output="sos")
    em = _filtered_energy(mid, lp)
    es = _filtered_energy(side, lp)
    del side
    low_s2m = 10 * np.log10(max(es / n, 1e-20) / max(em / n, 1e-20))

    # mono fold-down: [mid, mid] = 2 x mid energy (+3.01 dB)
    e_mono = _hop_energy(mid, sos, hop)
    mono_l = _gated(_blocks(e_mono, 4, hop, gain_db=10 * np.log10(2.0)))
    if ch == 1:  # mono file treated as dual-mono for the comparison
        integ_st = _gated(_blocks(e, 4, hop, gain_db=10 * np.log10(2.0)))
    else:
        integ_st = integ
    mono_drop = float(integ_st - mono_l)

    third = third_octave_levels(mid, sr)
    del mid, x
    bands = band_levels(third)
    curve = st[::10].round(2).tolist()

    return Analysis(
        name=name, sample_rate=sr, channels=ch, duration_s=round(n / sr, 2),
        integrated_lufs=round(integ, 2),
        max_short_term_lufs=round(float(np.max(st)), 2),
        max_momentary_lufs=round(float(np.max(mom)), 2),
        loudness_range_lu=round(lra, 2),
        true_peak_dbtp=round(float(tp), 2), sample_peak_dbfs=round(sp, 2), rms_dbfs=round(rms, 2),
        crest_factor_db=round(sp - rms, 2), plr_db=round(float(tp - integ), 2),
        clipped_runs=clip_runs, dc_offset_db=round(dc, 1),
        stereo_correlation=round(corr, 3), side_to_mid_db=round(float(s2m), 2),
        low_side_to_mid_db=round(float(low_s2m), 2), mono_loudness_drop_lu=round(mono_drop, 2),
        band_levels={k: (round(v, 2) if v is not None else None) for k, v in bands.items()},
        third_octave=third, short_term_curve=curve,
    )
