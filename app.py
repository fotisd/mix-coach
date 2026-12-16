"""Mix Coach - measured feedback on mixes and masters with FabFilter / iZotope
settings, plus side-by-side comparison of versions. Run: streamlit run app.py"""
from __future__ import annotations

import datetime as dt
import hashlib
import os

import streamlit as st

import advisor
import analysis
import charts
import matching
import headphones
import scoring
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
MAX_VERSIONS = 6
ICONS = {"high": "🔴", "medium": "🟠", "low": "🟡", "ok": "🟢"}

MODES = {
    "Analyse a mix": "mix",
    "Analyse a master": "master",
    "Mix + master together": "both",
    "Compare mixes": "cmp_mix",
    "Compare masters": "cmp_master",
}


@st.cache_data(show_spinner=False, max_entries=30, ttl=3600)
def run_analysis(_data: bytes, name: str, digest: str) -> dict:
    # the audio bytes are not hashed or stored by the cache; only the digest is the key
    return analysis.analyze(_data, name).to_dict()


def analyse_upload(up, name: str | None = None) -> dict:
    data = up.getvalue()
    res = run_analysis(data, name or up.name, hashlib.sha1(data).hexdigest())
    del data
    return res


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
    st.markdown("**Plugin settings:** FabFilter is always shown first.")
    extra = st.multiselect("Also show", ["iZotope", "Nectar"], default=["iZotope", "Nectar"],
                           format_func=lambda p: {"iZotope": "iZotope Ozone",
                                                  "Nectar": "iZotope Nectar 5 (vocals)"}[p])
    plugins = ["FabFilter"] + extra
    chain = st.text_area("Your current master chain (optional)",
                         placeholder="e.g. Pro-Q 4 -> Pro-C 2 -> Saturn 2 -> Pro-L 2")
    notes = st.text_area("What bothers you about the track? (optional)",
                         placeholder="e.g. vocals feel buried in the chorus, guitars harsh")
    ok, info = advisor.ai_available()
    use_ai = st.toggle("AI engineer write-up", value=ok, disabled=not ok,
                       help="Uses Azure OpenAI / OpenAI to turn the numbers into a prioritised plan.")
    if not ok:
        st.caption(f"AI write-up off: {info} Measured feedback still works.")

# ---------------------------------------------------------------- header + mode
st.title("🎛️ Mix Coach")
mode_label = st.radio("What do you want to do?", list(MODES), horizontal=True)
mode = MODES[mode_label]
if st.session_state.get("mode") != mode:          # switching mode clears old results
    st.session_state["mode"] = mode
    for k in ("results", "ai_text", "ai_cmp"):
        st.session_state.pop(k, None)

intro = {
    "mix": "Upload your **mix** (pre-master, no limiter on the bus) to get mix feedback.",
    "master": "Upload your **master** to get mastering feedback.",
    "both": "Upload your **mix and master** of the same song: you get feedback on the master "
            "plus what your mastering changed.",
    "cmp_mix": f"Upload **2 to {MAX_VERSIONS} mixes** of the same song to see which is best.",
    "cmp_master": f"Upload **2 to {MAX_VERSIONS} masters** of the same song to see which is best.",
}[mode]
st.write(intro + " Add a **reference** track for the most accurate tonal advice. "
         "Files are analysed in memory and not stored.")

# ---------------------------------------------------------------- uploads
ups = {}
if mode in ("mix", "master", "both"):
    cols = st.columns(3 if mode == "both" else 2)
    i = 0
    if mode in ("mix", "both"):
        ups["mix"] = cols[i].file_uploader("Your mix (pre-master)", type=AUDIO_TYPES, key="u_mix")
        i += 1
    if mode in ("master", "both"):
        ups["master"] = cols[i].file_uploader("Your master", type=AUDIO_TYPES, key="u_master")
        i += 1
    ups["reference"] = cols[i].file_uploader("Reference track (optional)", type=AUDIO_TYPES,
                                             key="u_ref_single")
    ready = all(ups[k] is not None for k in ups if k != "reference")
else:
    kind = "mix" if mode == "cmp_mix" else "master"
    c1, c2 = st.columns([2, 1])
    versions_up = c1.file_uploader(f"Your {kind}es" if kind == "mix" else "Your masters",
                                   type=AUDIO_TYPES, accept_multiple_files=True,
                                   key=f"u_versions_{kind}")
    ups["reference"] = c2.file_uploader("Reference track (optional)", type=AUDIO_TYPES,
                                        key="u_ref_cmp")
    versions_up = versions_up or []
    if len(versions_up) > MAX_VERSIONS:
        st.warning(f"Only the first {MAX_VERSIONS} files will be compared.")
        versions_up = versions_up[:MAX_VERSIONS]
    ready = len(versions_up) >= 2

if not ready:
    st.info({"mix": "Upload your mix to begin.", "master": "Upload your master to begin.",
             "both": "Upload both a mix and a master to begin."}.get(
        mode, "Upload at least two versions to compare."))
    st.stop()

if st.button("Analyse", type="primary"):
    st.session_state.pop("ai_text", None)
    st.session_state.pop("ai_cmp", None)
    res = {}
    try:
        with st.spinner("Measuring loudness, peaks, tonal balance and stereo image..."):
            if ups.get("reference") is not None:
                res["reference"] = analyse_upload(ups["reference"])
            if mode in ("mix", "master", "both"):
                for k in ("mix", "master"):
                    if ups.get(k) is not None:
                        res[k] = analyse_upload(ups[k])
            else:
                seen, vers = {}, []
                for up in versions_up:
                    name = up.name
                    seen[name] = seen.get(name, 0) + 1
                    if seen[name] > 1:
                        name = f"{name} ({seen[name]})"
                    vers.append(analyse_upload(up, name))
                res["versions"] = vers
    except Exception as e:  # unreadable / unsupported file
        st.error(f"Could not read one of the files: {e}")
        st.stop()
    st.session_state["results"] = res

results = st.session_state.get("results")
if not results:
    st.stop()

ref = results.get("reference")
ref_norm = False
if ref:
    auto = matching.looks_normalised(ref)
    choice = st.radio(
        f"What kind of reference is '{ref['name']}'?",
        ["Original master file (WAV/FLAC, bought or from the artist)",
         "Normalised streaming rip (YouTube/Spotify recording, ~-14 LUFS)"],
        index=1 if auto else 0, horizontal=True, key="ref_kind",
        help="Streaming services turn loud songs down to about -14 LUFS. A rip of that playback "
             "doesn't show the real master loudness, so loudness is not compared - punch (PLR), "
             "tone and width still are.")
    ref_norm = choice.startswith("Normalised")
    if auto:
        st.caption(f"Detected: the reference is a compressed file at {ref['integrated_lufs']:.1f} LUFS, "
                   f"so it looks like a normalised streaming rip. Change it above if that's wrong.")


# ---------------------------------------------------------------- shared renderers
def render_findings(findings: list):
    for f in findings:
        with st.expander(f"{ICONS[f['severity']]} {f['title']}  ·  {f['stage']}",
                         expanded=f["severity"] in ("high", "medium")):
            st.write(f["detail"])
            if "FabFilter" in plugins and f["fabfilter"]:
                st.markdown("**FabFilter**\n" + "\n".join(f"- {s}" for s in f["fabfilter"]))
            if "iZotope" in plugins and f["izotope"]:
                st.markdown("**iZotope Ozone**\n" + "\n".join(f"- {s}" for s in f["izotope"]))
            if "Nectar" in plugins and f.get("nectar"):
                st.markdown("**Nectar 5 (vocal)**\n" + "\n".join(f"- {s}" for s in f["nectar"]))


def render_score(sc: dict):
    c = st.columns([1, 3])
    c[0].metric("Overall score", f"{sc['total']}/100", scoring.grade(sc["total"]),
                delta_color="off")
    c[1].dataframe([{"Category": k, "Score": v, "Why": sc["notes"][k]}
                    for k, v in sc["categories"].items()],
                   width="stretch", hide_index=True)


def headline(a: dict, kind: str):
    m = st.columns(6)
    lo, hi = prof["master_lufs"]
    m[0].metric("Integrated", f"{a['integrated_lufs']:.1f} LUFS",
                help=f"Genre master target {lo:.0f} to {hi:.0f} LUFS" if kind == "master"
                else "Mix loudness is not judged - headroom and dynamics matter more")
    m[1].metric("True peak", f"{a['true_peak_dbtp']:+.1f} dBTP",
                help="Master: keep <= -1.0 dBTP. Mix: -6 to -3 dBTP.")
    m[2].metric("PLR", f"{a['plr_db']:.1f} dB", help="Peak-to-loudness ratio: higher = punchier")
    m[3].metric("Loudness range", f"{a['loudness_range_lu']:.1f} LU")
    m[4].metric("Stereo correlation", f"{a['stereo_correlation']:.2f}")
    m[5].metric("Width (side/mid)", f"{a['side_to_mid_db']:.1f} dB")


def measurements_table(tracks: list[tuple[str, dict]]):
    keys = [k for k in compact(tracks[0][1]) if k not in ("band_levels", "name")]
    rows = []
    for k in keys:
        row = {"Measurement": k.replace("_", " ")}
        for label, a in tracks:
            row[label] = a[k]
        rows.append(row)
    st.dataframe(rows, width="stretch", hide_index=True)
    st.markdown("**Band levels (dB vs 40 Hz-16 kHz mean)**")
    brows = []
    for b in [x[2] for x in analysis.BANDS]:
        row = {"Band": b, "Genre target": prof["bands"][b]}
        for label, a in tracks:
            row[label] = a["band_levels"].get(b)
        brows.append(row)
    st.dataframe(brows, width="stretch", hide_index=True)


def report_header() -> list:
    return [f"# Mix Coach report - {dt.date.today():%d %b %Y}", f"Mode: {mode_label}",
            f"Genre profile: {profile}", ""]


def ref_notice():
    if ref and ref["name"].lower().endswith((".mp3", ".ogg", ".m4a", ".aac")):
        st.caption(f"Note: the reference '{ref['name']}' is a compressed file. Its top end above "
                   f"~16 kHz may be cut, so the Air band comparison is less reliable. Use a WAV/FLAC "
                   f"reference when you can.")


def render_plan(steps: list):
    for i, s in enumerate(steps, 1):
        st.markdown(f"**Step {i}: {s['title']}**")
        st.markdown(s["why"])
        if "FabFilter" in plugins and s["fabfilter"]:
            st.markdown("FabFilter:\n" + "\n".join(f"- {x}" for x in s["fabfilter"]))
        if "iZotope" in plugins and s["izotope"]:
            st.markdown("iZotope Ozone:\n" + "\n".join(f"- {x}" for x in s["izotope"]))
        if "Nectar" in plugins and s.get("nectar"):
            st.markdown("Nectar 5 (vocal):\n" + "\n".join(f"- {x}" for x in s["nectar"]))


def render_mobile(mob: dict):
    st.metric("Phone + earbuds readiness", f"{mob['score']}/100",
              headphones.readiness_label(mob["score"]), delta_color="off")
    for t in mob["tips"]:
        if t["severity"] == "ok":
            st.markdown(f"🟢 **{t['title']}** - {t['why']}")
            continue
        with st.expander(f"{ICONS[t['severity']]} {t['title']}", expanded=t["severity"] in ("high", "medium")):
            st.write(t["why"])
            if "FabFilter" in plugins and t["fabfilter"]:
                st.markdown("**FabFilter**\n" + "\n".join(f"- {s}" for s in t["fabfilter"]))
            if "iZotope" in plugins and t["izotope"]:
                st.markdown("**iZotope**\n" + "\n".join(f"- {s}" for s in t["izotope"]))
            if "Nectar" in plugins and t.get("nectar"):
                st.markdown("**Nectar 5 (vocal)**\n" + "\n".join(f"- {s}" for s in t["nectar"]))
    st.markdown("**AirPods / phone listening checklist**\n" + "\n".join(f"- {c}" for c in mob["checks"]))


def mobile_markdown(mob: dict) -> str:
    out = [f"Readiness: {mob['score']}/100 ({headphones.readiness_label(mob['score'])})", ""]
    for t in mob["tips"]:
        out.append(f"- **{t['title']}** ({t['severity']}): {t['why']}")
        if "FabFilter" in plugins:
            out += [f"  - FabFilter: {s}" for s in t["fabfilter"]]
        if "iZotope" in plugins:
            out += [f"  - iZotope: {s}" for s in t["izotope"]]
        if "Nectar" in plugins:
            out += [f"  - Nectar: {s}" for s in t.get("nectar", [])]
    out += ["", "Checklist:"] + [f"- {c}" for c in mob["checks"]]
    return "\n".join(out)


# ================================================================ single / both
if mode in ("mix", "master", "both"):
    mix, master = results.get("mix"), results.get("master")
    findings = advisor.rule_based_findings(compact(mix), compact(master), compact(ref), profile)
    main_kind = "master" if master else "mix"
    main = master or mix
    sc = (scoring.score_master(main, profile, ref) if main_kind == "master"
          else scoring.score_mix(main, profile, ref))

    st.subheader(f"Your {main_kind}: {main['name']}")
    if master and advisor.looks_unlimited(master):
        st.warning("⚠️ " + advisor.unlimited_warning(master))
    if mix and master and abs(master["integrated_lufs"] - mix["integrated_lufs"]) < 1.0 \
            and abs(master["true_peak_dbtp"] - mix["true_peak_dbtp"]) < 0.5:
        st.warning("⚠️ **Your mix and master measure almost the same.** Did you upload the same "
                   "file twice, or export the master without the mastering chain?")
    headline(main, main_kind)
    render_score(sc)
    mt = matching.match_score(main, ref, main_kind, ref_norm) if ref else None
    if mt:
        c = st.columns([1, 3])
        c[0].metric(f"Match to '{ref['name']}'", f"{mt['total']}/100", matching.match_label(mt["total"]),
                    delta_color="off")
        c[1].markdown(f"**Biggest tonal differences:** {mt['biggest']}  \n"
                      + " · ".join(f"{k}: {v}" for k, v in mt["categories"].items()))
        ref_notice()

    mob = headphones.mobile_tips(main, main_kind, profile, ref)
    tab_names = ["Feedback & settings"] + (["Match the reference"] if mt else []) + \
        ["📱 Phone & headphones", "Charts", "All measurements"]
    tabs = st.tabs(tab_names)
    tab_fb, tab_charts, tab_numbers = tabs[0], tabs[-2], tabs[-1]
    with tabs[-3]:
        st.markdown(f"### Optimise this {main_kind} for phones with earbuds (e.g. AirPods)")
        render_mobile(mob)
    if mt:
        with tabs[1]:
            st.markdown(f"### Step by step: get closer to '{ref['name']}'")
            render_plan(matching.match_plan(main, ref, main_kind, mt, profile))
    with tab_fb:
        if use_ai:
            if "ai_text" not in st.session_state:
                with st.spinner("Your AI engineer is writing the plan..."):
                    try:
                        st.session_state["ai_text"] = advisor.ai_advice(
                            compact(mix), compact(master), compact(ref),
                            findings + [{"stage": "phone/earbuds", **t} for t in mob["tips"]],
                            profile, plugins, chain, notes)
                    except Exception as e:
                        st.session_state["ai_text"] = f"_AI write-up unavailable: {e}_"
            st.markdown("## AI engineer's plan")
            st.markdown(st.session_state["ai_text"])
            st.divider()
        if sc["pros"]:
            st.success("**What's working**\n" + "\n".join(f"- {p}" for p in sc["pros"]))
        st.markdown(f"## {main_kind.capitalize()} feedback")
        render_findings(findings)
        if master:
            st.markdown("### What streaming services will do")
            st.table([{"Service": s, "Reference level": f"{v:.0f} LUFS",
                       "Turns your master down by": f"{max(0.0, master['integrated_lufs'] - v):.1f} dB"}
                      for s, v in STREAMING.items()])
        st.caption("Settings are measured starting points. Fine-tune by ear and always compare "
                   "level-matched (bypass with equal loudness).")
        report = report_header()
        for key, a in (("Mix", mix), ("Master", master), ("Reference", ref)):
            if a:
                report.append(f"**{key} - {a['name']}**: {a['integrated_lufs']:.1f} LUFS, "
                              f"{a['true_peak_dbtp']:+.1f} dBTP, PLR {a['plr_db']:.1f} dB, "
                              f"LRA {a['loudness_range_lu']:.1f} LU, width {a['side_to_mid_db']:.1f} dB")
        report += ["", f"**Score: {sc['total']}/100 ({scoring.grade(sc['total'])})**", ""]
        if mt:
            report += [f"## Match to reference '{ref['name']}': {mt['total']}/100 ({matching.match_label(mt['total'])})",
                       matching.plan_markdown(matching.match_plan(main, ref, main_kind, mt, profile), plugins), ""]
        report += ["## Phone & headphones (AirPods)", mobile_markdown(mob), ""]
        if st.session_state.get("ai_text"):
            report += ["## AI engineer's plan", st.session_state["ai_text"], ""]
        report += ["## Measured findings", advisor.findings_markdown(findings, plugins)]
        st.download_button("Download report (Markdown)", "\n".join(report),
                           file_name="mix_coach_report.md", mime="text/markdown")

    with tab_charts:
        tracks = {k: v for k, v in (("mix", mix), ("master", master), ("reference", ref)) if v}
        target = ref["band_levels"] if ref else prof["bands"]
        st.pyplot(charts.tonal_balance({k: v for k, v in tracks.items() if k != "reference"},
                                       target, f"Reference: {ref['name']}" if ref else f"{profile} target"))
        st.pyplot(charts.spectrum(tracks))
        st.pyplot(charts.loudness_over_time(tracks, prof["master_lufs"] if master else None))

    with tab_numbers:
        measurements_table([(lbl, a) for lbl, a in (("Mix", mix), ("Master", master),
                                                    ("Reference", ref)) if a])

# ================================================================ compare
else:
    kind = "mix" if mode == "cmp_mix" else "master"
    vers = results["versions"]
    score_fn = scoring.score_mix if kind == "mix" else scoring.score_master
    scored = sorted(((score_fn(v, profile, ref), v) for v in vers),
                    key=lambda t: t[0]["total"], reverse=True)
    best_sc, best = scored[0]
    runner = scored[1][0]["total"]

    st.subheader(f"Comparison of {len(vers)} {kind}es" if kind == "mix"
                 else f"Comparison of {len(vers)} masters")
    if best_sc["total"] - runner <= 2:
        st.info(f"🏆 **{best['name']}** scores highest ({best_sc['total']}/100), but it's very close "
                f"to the next version ({runner}/100). Let your ears decide.")
    else:
        st.success(f"🏆 **{best['name']}** is the strongest {kind} ({best_sc['total']}/100, "
                   f"{scoring.grade(best_sc['total'])}).")
    if kind == "master":
        flagged = [v for v in vers if advisor.looks_unlimited(v)]
        if flagged:
            names = ", ".join(v["name"] for v in flagged)
            st.warning(
                f"⚠️ **{len(flagged)} of {len(vers)} files look like unlimited mixes, not masters:** "
                f"{names}. They measure quieter than -13 LUFS with a PLR of 13 dB or more (a limited "
                f"master is usually around 7-10 dB), so their loudness scores are not meaningful. "
                f"Was your limiter included in the export? In Cubase, check that the limiter is on "
                f"the **Stereo Out** (not the Control Room), the export source is the Stereo Out, "
                f"and you read the **Integrated** value on the loudness meter. To verify, import the "
                f"exported WAV into an empty project and measure it.")
    if kind == "mix":
        st.caption("Mixes are not rewarded for being louder: headroom, dynamics, tonal balance and "
                   "stereo image decide the score.")
    else:
        st.caption("Louder is not automatically better: masters are scored on loudness in the "
                   "genre range, safe peaks, punch (PLR), tonal balance and stereo image.")

    mobs = {v["name"]: headphones.mobile_tips(v, kind, profile, ref) for _, v in scored}

    # --- the main comparison table
    rows = []
    for rank, (sc, v) in enumerate(scored, 1):
        rows.append({
            "Rank": rank,
            "Version": v["name"],
            "Score": sc["total"],
            "Grade": scoring.grade(sc["total"]),
            "LUFS": round(float(v["integrated_lufs"]), 1),
            "True peak (dBTP)": round(float(v["true_peak_dbtp"]), 1),
            "PLR (dB)": round(float(v["plr_db"]), 1),
            "LRA (LU)": round(float(v["loudness_range_lu"]), 1),
            "Width (dB)": round(float(v["side_to_mid_db"]), 1),
            "Phone/earbuds": mobs[v["name"]]["score"],
            "Pros": " • ".join(sc["pros"]) or "-",
            "Cons": " • ".join((["⚠️ Looks unlimited - check export"]
                                if kind == "master" and advisor.looks_unlimited(v) else [])
                               + sc["cons"]) or "-",
        })
    st.dataframe(rows, width="stretch", hide_index=True,
                 column_config={
                     "Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100,
                                                              format="%d"),
                     "Phone/earbuds": st.column_config.NumberColumn(
                         "Phone/earbuds", help="Readiness for phones with earbuds/AirPods (0-100)"),
                     "Pros": st.column_config.TextColumn("Pros", width="large"),
                     "Cons": st.column_config.TextColumn("Cons", width="large"),
                 })

    # --- match to reference
    matches = {}
    if ref:
        matches = {v["name"]: matching.match_score(v, ref, kind, ref_norm) for _, v in scored}
        closest = max(matches, key=lambda n: matches[n]["total"])
        st.markdown(f"### 🎯 How close each version is to '{ref['name']}'")
        st.success(f"**{closest}** is the closest to the reference ({matches[closest]['total']}/100, "
                   f"{matching.match_label(matches[closest]['total'])}).")
        mrows = []
        for _, v in sorted(scored, key=lambda t: matches[t[1]["name"]]["total"], reverse=True):
            m = matches[v["name"]]
            r = {"Version": v["name"], "Match": m["total"], "Verdict": matching.match_label(m["total"])}
            r.update(m["categories"])
            r["Biggest tonal differences"] = m["biggest"]
            if kind == "master" and not ref_norm:
                r["LUFS vs ref"] = m["d_lufs"]
            if kind == "master":
                r["PLR vs ref"] = m["d_plr"]
            r["Width vs ref (dB)"] = m["d_width"]
            mrows.append(r)
        st.dataframe(mrows, width="stretch", hide_index=True,
                     column_config={"Match": st.column_config.ProgressColumn(
                         "Match", min_value=0, max_value=100, format="%d"),
                         "Biggest tonal differences": st.column_config.TextColumn(width="large")})
        st.caption("Match score = how similar the version is to the reference (tonal shape, width, "
                   "low-end focus" + ((", and punch - loudness is skipped because the reference is a "
                                      "normalised streaming rip" if ref_norm else ", loudness and punch")
                                     if kind == "master" else
                                      "; loudness is ignored because a mix should be quieter than a "
                                      "finished reference") + "). It's separate from the quality score above.")
        ref_notice()

    # --- how they'll sound once normalised on streaming
    if kind == "master":
        with st.expander("🎧 How these will sound on Spotify / YouTube (normalised to about -14 LUFS)",
                         expanded=bool(ref_norm)):
            srows = []
            for _, v in scored + ([(None, ref)] if ref else []):
                L = v["integrated_lufs"]
                srows.append({"Track": v["name"] + (" (reference)" if v is ref else ""),
                              "File loudness (LUFS)": round(float(L), 1),
                              "Spotify/YouTube turn it down by (dB)": round(max(0.0, L + 14), 1),
                              "Punch at playback - PLR (dB)": round(float(v["plr_db"]), 1)})
            st.dataframe(srows, width="stretch", hide_index=True)
            st.caption("Normalisation only turns loud tracks down (YouTube never turns quiet ones up), "
                       "so on streaming everything plays at about the same level. What you then hear is "
                       "punch (PLR - higher is punchier), tone and width. A louder master gains nothing "
                       "there; it only loses punch. Quieter than -14 LUFS stays quieter on YouTube.")

    # --- category winners
    st.markdown("### Category scores")
    cats = list(best_sc["categories"])
    crow = []
    for sc, v in scored:
        r = {"Version": v["name"]}
        r.update({c: sc["categories"][c] for c in cats})
        r["Total"] = sc["total"]
        crow.append(r)
    st.dataframe(crow, width="stretch", hide_index=True)
    winners = []
    for c in cats:
        top = max(s["categories"][c] for s, _ in scored)
        names = [v["name"] for s, v in scored if s["categories"][c] == top]
        if len(names) < len(scored):
            winners.append(f"- **{c}:** {', '.join(names)}")
    if winners:
        st.markdown("**Best in each category**\n" + "\n".join(winners))

    names = ["Verdict"] + (["Match the reference"] if ref else []) + \
        ["Feedback per version", "📱 Phone & headphones", "Charts", "All measurements"]
    tabs = st.tabs(names)
    tab_ai, tab_detail, tab_charts, tab_numbers = tabs[0], tabs[-4], tabs[-2], tabs[-1]
    with tabs[-3]:
        best_mob = max(mobs, key=lambda n: mobs[n]["score"])
        st.markdown(f"**{best_mob}** translates best to phones with earbuds "
                    f"({mobs[best_mob]['score']}/100). Tips per version:")
        for i, (_, v) in enumerate(sorted(scored, key=lambda t: mobs[t[1]["name"]]["score"], reverse=True)):
            with st.expander(f"📱 {v['name']}  ·  {mobs[v['name']]['score']}/100", expanded=i == 0):
                render_mobile(mobs[v["name"]])
    if ref:
        with tabs[1]:
            st.markdown(f"Step-by-step plans to get each version closer to **{ref['name']}**, "
                        f"closest version first.")
            order = sorted(scored, key=lambda t: matches[t[1]["name"]]["total"], reverse=True)
            for i, (_, v) in enumerate(order):
                m = matches[v["name"]]
                with st.expander(f"🎯 {v['name']}  ·  match {m['total']}/100", expanded=i == 0):
                    render_plan(matching.match_plan(v, ref, kind, m, profile))

    with tab_ai:
        if use_ai:
            if "ai_cmp" not in st.session_state:
                with st.spinner("Your AI engineer is comparing the versions..."):
                    try:
                        st.session_state["ai_cmp"] = advisor.ai_compare(
                            kind, [{"name": v["name"], "score": sc, "measurements": compact(v),
                              "match_to_reference": matches.get(v["name"]),
                              "phone_earbuds": {"score": mobs[v["name"]]["score"],
                                                "issues": [t["title"] for t in mobs[v["name"]]["tips"]
                                                           if t["severity"] != "ok"]}}
                                   for sc, v in scored], compact(ref), profile, plugins, notes)
                    except Exception as e:
                        st.session_state["ai_cmp"] = f"_AI comparison unavailable: {e}_"
            st.markdown(st.session_state["ai_cmp"])
        else:
            for rank, (sc, v) in enumerate(scored, 1):
                st.markdown(f"**{rank}. {v['name']} - {sc['total']}/100 ({scoring.grade(sc['total'])})**")
                if sc["pros"]:
                    st.markdown("👍 " + "  \n👍 ".join(sc["pros"]))
                if sc["cons"]:
                    st.markdown("👎 " + "  \n👎 ".join(sc["cons"]))
            st.caption("Turn on the AI engineer write-up in the sidebar for a written verdict and "
                       "a plan to combine the best of each version.")

    with tab_detail:
        for sc, v in scored:
            with st.expander(f"{v['name']}  ·  {sc['total']}/100"):
                fs = advisor.rule_based_findings(compact(v) if kind == "mix" else None,
                                                 compact(v) if kind == "master" else None,
                                                 compact(ref), profile)
                render_findings([f for f in fs if f["severity"] != "ok"] or fs)

    with tab_charts:
        tracks = {f"v{i}": v for i, (_, v) in enumerate(scored)}
        target = ref["band_levels"] if ref else prof["bands"]
        st.pyplot(charts.tonal_balance(tracks, target,
                                       f"Reference: {ref['name']}" if ref else f"{profile} target"))
        if ref:
            tracks["reference"] = ref
        st.pyplot(charts.spectrum(tracks))
        st.pyplot(charts.loudness_over_time(tracks, prof["master_lufs"] if kind == "master" else None))

    with tab_numbers:
        measurements_table([(v["name"], v) for _, v in scored] + ([("Reference", ref)] if ref else []))

    # --- download
    rep = report_header() + ["| Rank | Version | Score | LUFS | TP | PLR | Pros | Cons |",
                             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        rep.append(f"| {r['Rank']} | {r['Version']} | {r['Score']} | {r['LUFS']:.1f} | "
                   f"{r['True peak (dBTP)']:+.1f} | {r['PLR (dB)']:.1f} | {r['Pros']} | {r['Cons']} |")
    if ref:
        rep += ["", f"## Match to reference '{ref['name']}'"]
        for _, v in sorted(scored, key=lambda t: matches[t[1]["name"]]["total"], reverse=True):
            m = matches[v["name"]]
            rep += ["", f"### {v['name']}: {m['total']}/100 ({matching.match_label(m['total'])})",
                    matching.plan_markdown(matching.match_plan(v, ref, kind, m, profile), plugins)]
    rep += ["", "## Phone & headphones (AirPods)"]
    for _, v in scored:
        rep += ["", f"### {v['name']}", mobile_markdown(mobs[v["name"]])]
    if st.session_state.get("ai_cmp"):
        rep += ["", "## Verdict", st.session_state["ai_cmp"]]
    st.download_button("Download comparison (Markdown)", "\n".join(rep),
                       file_name="mix_coach_comparison.md", mime="text/markdown")
