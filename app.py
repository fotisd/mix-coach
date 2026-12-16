"""Mix Coach - upload your mix and master, get measured feedback and
FabFilter / iZotope settings. Run with:  streamlit run app.py"""
from __future__ import annotations

import datetime as dt
import hashlib
import os

import streamlit as st

import advisor
import analysis
import charts
from targets import PROFILES, STREAMING

st.set_page_config(page_title="Mix Coach", page_icon="🎛️", layout="wide")

# Streamlit secrets -> environment (works on Streamlit Cloud, HF Spaces and Azure)
try:
    for _k in ("OPENAI_API_KEY", "OPENAI_MODEL", "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY",
               "AZURE_OPENAI_DEPLOYMENT", "AZURE_OPENAI_API_VERSION", "APP_PASSWORD"):
        if _k in st.secrets and not os.getenv(_k):
            os.environ[_k] = str(st.secrets[_k])
except Exception:
    pass

# Optional simple password gate (set APP_PASSWORD to enable)
if os.getenv("APP_PASSWORD"):
    if not st.session_state.get("auth"):
        pw = st.text_input("Password", type="password")
        if pw and pw == os.getenv("APP_PASSWORD"):
            st.session_state["auth"] = True
            st.rerun()
        st.stop()

AUDIO_TYPES = ["wav", "aif", "aiff", "flac", "mp3", "ogg"]


@st.cache_data(show_spinner=False, max_entries=20)
def run_analysis(data: bytes, name: str, _digest: str) -> dict:
    return analysis.analyze(data, name).to_dict()


def compact(a: dict | None) -> dict | None:
    if a is None:
        return None
    return {k: v for k, v in a.items() if k not in ("third_octave", "short_term_curve")}


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Settings")
    profile = st.selectbox("Genre profile", list(PROFILES), index=0)
    prof = PROFILES[profile]
    st.caption(prof["notes"])
    plugins = st.multiselect("Show settings for", ["FabFilter", "iZotope"],
                             default=["FabFilter", "iZotope"])
    chain = st.text_area("Your current master chain (optional)",
                         placeholder="e.g. Pro-Q 4 -> Pro-C 2 -> Saturn 2 -> Pro-L 2")
    notes = st.text_area("What bothers you about the track? (optional)",
                         placeholder="e.g. vocals feel buried in the chorus, guitars harsh")
    ok, info = advisor.ai_available()
    use_ai = st.toggle("AI engineer write-up", value=ok, disabled=not ok,
                       help="Uses Azure OpenAI / OpenAI to turn the numbers into a prioritised plan.")
    if not ok:
        st.caption(f"AI write-up off: {info} Measured feedback still works.")

# ---------------------------------------------------------------- main
st.title("🎛️ Mix Coach")
st.write("Upload your **mix** and/or **master** (WAV, AIFF, FLAC or MP3). Add a **reference** "
         "track you'd like to sound like for the most accurate tonal advice. Files are analysed "
         "in memory and not stored.")

c1, c2, c3 = st.columns(3)
up_mix = c1.file_uploader("Your mix (pre-master)", type=AUDIO_TYPES)
up_master = c2.file_uploader("Your master", type=AUDIO_TYPES)
up_ref = c3.file_uploader("Reference track (optional)", type=AUDIO_TYPES)

if not (up_mix or up_master):
    st.info("Upload at least a mix or a master to begin.")
    st.stop()

if st.button("Analyse", type="primary"):
    st.session_state.pop("ai_text", None)
    results = {}
    try:
        with st.spinner("Measuring loudness, peaks, tonal balance and stereo image..."):
            for key, up in (("mix", up_mix), ("master", up_master), ("reference", up_ref)):
                if up is not None:
                    data = up.getvalue()
                    results[key] = run_analysis(data, up.name, hashlib.sha1(data).hexdigest())
    except Exception as e:  # unreadable / unsupported file
        st.error(f"Could not read one of the files: {e}")
        st.stop()
    st.session_state["results"] = results

results = st.session_state.get("results")
if not results:
    st.stop()

mix, master, ref = results.get("mix"), results.get("master"), results.get("reference")
findings = advisor.rule_based_findings(compact(mix), compact(master), compact(ref), profile)

# --- headline metrics
main = master or mix
st.subheader(f"Headline numbers - {'master' if master else 'mix'}: {main['name']}")
m = st.columns(6)
lo, hi = prof["master_lufs"]
m[0].metric("Integrated", f"{main['integrated_lufs']:.1f} LUFS",
            help=f"Genre master target {lo:.0f} to {hi:.0f} LUFS")
m[1].metric("True peak", f"{main['true_peak_dbtp']:+.1f} dBTP", help="Keep <= -1.0 dBTP")
m[2].metric("PLR", f"{main['plr_db']:.1f} dB", help="Peak-to-loudness ratio: higher = punchier")
m[3].metric("Loudness range", f"{main['loudness_range_lu']:.1f} LU")
m[4].metric("Stereo correlation", f"{main['stereo_correlation']:.2f}")
m[5].metric("Width (side/mid)", f"{main['side_to_mid_db']:.1f} dB")

tab_fb, tab_charts, tab_numbers = st.tabs(["Feedback & settings", "Charts", "All measurements"])

with tab_fb:
    if use_ai:
        if "ai_text" not in st.session_state:
            with st.spinner("Your AI engineer is writing the plan..."):
                try:
                    st.session_state["ai_text"] = advisor.ai_advice(
                        compact(mix), compact(master), compact(ref), findings, profile,
                        plugins, chain, notes)
                except Exception as e:
                    st.session_state["ai_text"] = f"_AI write-up unavailable: {e}_"
        st.markdown("## AI engineer's plan")
        st.markdown(st.session_state["ai_text"])
        st.divider()
    st.markdown("## Measured findings")
    icons = {"high": "🔴", "medium": "🟠", "low": "🟡", "ok": "🟢"}
    for f in findings:
        with st.expander(f"{icons[f['severity']]} {f['title']}  ·  {f['stage']}",
                         expanded=f["severity"] in ("high", "medium")):
            st.write(f["detail"])
            if "FabFilter" in plugins and f["fabfilter"]:
                st.markdown("**FabFilter**\n" + "\n".join(f"- {s}" for s in f["fabfilter"]))
            if "iZotope" in plugins and f["izotope"]:
                st.markdown("**iZotope Ozone**\n" + "\n".join(f"- {s}" for s in f["izotope"]))
    if master:
        st.markdown("### What streaming services will do")
        rows = [{"Service": s, "Reference level": f"{v:.0f} LUFS",
                 "Turns your master down by": f"{max(0.0, master['integrated_lufs'] - v):.1f} dB"}
                for s, v in STREAMING.items()]
        st.table(rows)
    st.caption("Settings are measured starting points. Fine-tune by ear and always compare "
               "level-matched (bypass with equal loudness).")

    report = [f"# Mix Coach report - {dt.date.today():%d %b %Y}", f"Genre profile: {profile}", ""]
    for key, a in (("Mix", mix), ("Master", master), ("Reference", ref)):
        if a:
            report.append(f"**{key} - {a['name']}**: {a['integrated_lufs']:.1f} LUFS, "
                          f"{a['true_peak_dbtp']:+.1f} dBTP, PLR {a['plr_db']:.1f} dB, "
                          f"LRA {a['loudness_range_lu']:.1f} LU, width {a['side_to_mid_db']:.1f} dB")
    report.append("")
    if st.session_state.get("ai_text"):
        report += ["## AI engineer's plan", st.session_state["ai_text"], ""]
    report += ["## Measured findings", advisor.findings_markdown(findings, plugins)]
    st.download_button("Download report (Markdown)", "\n".join(report),
                       file_name="mix_coach_report.md", mime="text/markdown")

with tab_charts:
    tracks = {k: v for k, v in (("mix", mix), ("master", master), ("reference", ref)) if v}
    target = ref["band_levels"] if ref else prof["bands"]
    st.pyplot(charts.tonal_balance({k: v for k, v in tracks.items() if k != "reference"} or tracks,
                                   target, f"Reference: {ref['name']}" if ref else f"{profile} target"))
    st.pyplot(charts.spectrum(tracks))
    st.pyplot(charts.loudness_over_time(tracks, prof["master_lufs"]))

with tab_numbers:
    keys = [k for k in compact(main) if k not in ("band_levels", "name")]
    table = []
    for k in keys:
        row = {"Measurement": k.replace("_", " ")}
        for label, a in (("Mix", mix), ("Master", master), ("Reference", ref)):
            if a:
                row[label] = a[k]
        table.append(row)
    st.dataframe(table, use_container_width=True, hide_index=True)
    st.markdown("**Band levels (dB vs 40 Hz-16 kHz mean)**")
    brows = []
    for b in [x[2] for x in analysis.BANDS]:
        row = {"Band": b, "Genre target": prof["bands"][b]}
        for label, a in (("Mix", mix), ("Master", master), ("Reference", ref)):
            if a:
                row[label] = a["band_levels"].get(b)
        brows.append(row)
    st.dataframe(brows, use_container_width=True, hide_index=True)
