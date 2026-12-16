# Mix Coach

Mix Coach is a web app that measures your **mix** and **master** and gives you specific feedback.
For each issue it suggests starting settings for **FabFilter** (Pro-Q 4, Pro-C 2, Pro-L 2, Pro-DS, Pro-MB, Saturn 2),
always shown first, plus optional **iZotope Ozone 11** and **iZotope Nectar 5** (vocals).
It has genre profiles for **modern indie rock**, **pop rock**, **funk** and **Entechno**.

## Five ways to use it

| Mode | What you upload | What you get |
|---|---|---|
| **Analyse a mix** | One mix | Mix feedback and a score out of 100 |
| **Analyse a master** | One master | Mastering feedback, streaming check and a score |
| **Mix + master together** | A mix and its master | Master feedback plus what your mastering changed |
| **Compare mixes** | 2 to 6 mixes of one song | Ranked table with scores, measurements, pros and cons |
| **Compare masters** | 2 to 6 masters of one song | Same, judged on mastering criteria |

You can add a reference track in every mode. With a reference you also get:
- a **match score** (0-100) showing how close each version is to the reference, and
- a **step-by-step plan** to get closer (tonal balance, low end, width, punch, loudness).

Every mode also has a **📱 Phone & headphones** tab: a readiness score and separate tips for
phones with earbuds such as AirPods (harshness, bass audibility, width, vocal clarity in noise,
Bluetooth-safe peaks), plus a listening checklist.

### YouTube / streaming references
After analysing with a reference, choose whether it is an **original master file** (WAV/FLAC) or a
**normalised streaming rip** (~-14 LUFS). The app auto-detects compressed files around -14 LUFS.
For normalised rips, loudness is not compared (punch/PLR, tone and width still are), and the plan
estimates the original master loudness from the reference's PLR. Compare masters also shows how
every version will sound once Spotify/YouTube normalise it.

If a "master" measures quiet and very dynamic, the app warns that the limiter was probably not
included in the export (common in Cubase when the limiter sits on the Control Room).

### How the score works
- **Mixes** are scored on headroom (20%), dynamics (20%), tonal balance (35%), stereo (20%) and
  technical issues (5%). A mix is not rewarded for being loud.
- **Masters** are scored on loudness within the genre range (20%), safe peaks (20%), punch/PLR (20%),
  tonal balance (25%) and stereo (15%). Louder than the genre range loses points.
- Tonal balance is judged against your reference track when you upload one, otherwise against the
  genre target. The score is a guide: always confirm by ear at matched loudness.

## What it measures

| Area | Measurements |
|---|---|
| Loudness | Integrated, short-term and momentary LUFS (ITU-R BS.1770-4 / EBU R128), loudness range |
| Peaks | True peak (4x oversampled), sample peak, clipping detection |
| Dynamics | Peak-to-loudness ratio (PLR), crest factor, how much your mastering reduced dynamics |
| Tonal balance | 1/3-octave spectrum and 9 named bands (Sub to Air), compared with a reference track or the genre target |
| Stereo | Correlation, width (side/mid), mono-ness below 120 Hz, loudness lost in mono |
| Mix vs. master | Gain added, PLR change, EQ and width changes made in mastering |
| Streaming | How much Spotify, Apple Music, YouTube, Amazon and Tidal will turn your master down |

The app works without an AI key: the measured findings and plugin settings are produced by the app itself.
If you add an AI key, it also writes a prioritised plan: a verdict, priority fixes, a suggested mastering
chain and listening checks. The plan uses your plugin chain and your notes.

## Tips for accurate results

- Upload **full songs** as 24-bit WAV/AIFF/FLAC. MP3 works but is less accurate in the top end.
- Use a **reference track** you own in lossless format. Modern indie-rock or pop-rock releases with the
  sound you want work best. A good reference beats any genre target.
- Export the mix **without** a limiter on the mix bus, with peaks around -6 to -3 dBFS.
- The suggested settings are **starting points**. Adjust them by ear and compare at matched loudness.

---

## Put it online (choose one)

### Option A: Streamlit Community Cloud (free, no server, about 10 minutes)
1. Create a free account at github.com. Click **New repository**, name it `mix-coach`, and set it
   to Private if you prefer.
2. Click **Add file > Upload files**. Drag in everything from this folder, including the `.streamlit`
   folder, then click **Commit**.
3. Go to **share.streamlit.io**, sign in with GitHub and click **Create app**. Choose your repo,
   branch `main` and main file `app.py`.
4. Open **Advanced settings > Secrets** and paste your settings (see "AI key" below). Add
   `APP_PASSWORD = "choose-a-password"` if you want the app to be private.
5. Click **Deploy**. You get a link like `https://mix-coach.streamlit.app`.

### Option B: Azure Container Apps (scales to zero, so you pay only when it is used)
You need an Azure subscription and the Azure CLI (`az`). From this folder, run:
```bash
az login
az containerapp up \
  --name mix-coach --resource-group mix-coach-rg --location westeurope \
  --source . --ingress external --target-port 8501 \
  --env-vars OPENAI_API_KEY=<your-key> APP_PASSWORD=<choose-a-password>
```
The command builds the container from the included `Dockerfile` and prints the public URL.
Run the same command again to deploy updates. For Azure OpenAI, replace `OPENAI_API_KEY` with the
`AZURE_OPENAI_*` variables below. For a production setup, store keys as Container Apps secrets.

### Run it on your own computer (optional, for testing)
```bash
pip install -r requirements.txt
streamlit run app.py
```

## AI key (optional)
Use **one** of the two options below. On Streamlit Cloud, add them as Secrets. On Azure, add them as
environment variables.
```toml
# Option 1: OpenAI
OPENAI_API_KEY = "sk-..."
OPENAI_MODEL = "gpt-4o"            # optional

# Option 2: Azure OpenAI
AZURE_OPENAI_ENDPOINT = "https://<your-resource>.openai.azure.com/"
AZURE_OPENAI_API_KEY = "..."
AZURE_OPENAI_DEPLOYMENT = "gpt-4o" # your deployment name
```
Each analysis sends about 2,000 tokens of numbers. The audio itself is never sent.

## Files
| File | Purpose |
|---|---|
| `app.py` | The web app (upload, charts, feedback, report download) |
| `analysis.py` | Measurement engine (loudness, true peak, spectrum, stereo) |
| `advisor.py` | Rules for FabFilter and iZotope settings, plus the AI write-up |
| `matching.py` | Match-to-reference score and step-by-step plan |
| `headphones.py` | Phone + earbuds (AirPods) checks and tips |
| `nectar.py` | Lead-vocal settings (FabFilter and Nectar 5) |
| `scoring.py` | Scores (0-100), pros and cons used for comparisons |
| `targets.py` | Genre profiles. Edit these to tune loudness and tonal targets |
| `charts.py` | Charts for tonal balance, spectrum and loudness over time |
| `Dockerfile`, `requirements.txt`, `.streamlit/config.toml` | Hosting setup |

## Limits
- The app measures the stereo file. It cannot see your plugin settings or hear individual
  instruments, so its "fix it in the mix" tips are informed guesses about common causes.
- Genre targets are approximate. Upload a reference track for the most reliable tonal advice.
- Loudness range (LRA) is only judged on files longer than 60 seconds.
