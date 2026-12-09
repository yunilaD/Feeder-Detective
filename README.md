# 🔎 Feeder Detective

**Neighbours pool the data their solar inverter apps already have. Gemini reads any brand's screenshots, an AI detective compares the homes on one timeline, and it tells everyone whether the problem is the street's voltage or one inverter's settings, in Sinhala, Tamil or English.**

Built for the DevFest Sri Lanka 2026 AI Kasthiram hackathon (Sustainability track).

## The problem

At noon, many homes on one street export rooftop solar power and the street's voltage rises, most at the far end of the line. Inverters then switch off for safety, or switch off too early because their protection settings are too strict. One home looking at its own app can't tell which. **Comparing neighbours can.**

| What we see | Likely cause | Who fixes it |
|---|---|---|
| Several far-end homes switch off together, voltage above the 243.8 V reference | Street voltage too high | Electricity distributor |
| One home switches off while a neighbour at higher voltage keeps running | Inverter settings too strict | Registered installer, with the distributor's written permission |

## Features

The app is a guided 5-step flow. A stepper at the top shows the current step and ticks off completed ones; every step ends with a **Next** button.

1. **Street**: an editable table of homes (code, position from the transformer, system size, consent) next to a **street diagram**: transformer, power line and one house per home, placed by position.
2. **Upload**: one card per home with consent, drag-and-drop for screenshots (PNG, JPG) or CSV exports, and the date of the data. **Read all with Gemini** reads every file with a progress bar. Each result shows readings and alarms found, whether values were read from text or estimated from a chart, a confidence label, and whether the answer came live, from the cache or from offline mode. Every extraction can be checked and corrected before it is added. A bad file gets a friendly message and never stops the others.
3. **Timeline**: four headline numbers (homes analysed, switch-offs, minutes above the legal limit, highest voltage), then the **3D street digital twin** that replays the day. Below it, a switch between a **3D voltage landscape** and the 2D charts: a voltage chart with the 243.8 V limit and a red mark at every switch-off, and a solar output chart with a strip showing which home was off and when.
4. **Investigate**: one button runs the AI investigation. A live status box lists every tool the agent calls. Results: a summary banner, the 3D street twin with each likely cause marked, finding cards that separate **OBSERVED** facts from **ESTIMATED** conclusions with "who can fix it", the full tool trace, a cross-check against a rule-based engine, and a table of every switch-off.
5. **Reports**: a note for each homeowner in English, Sinhala and Tamil, a document-style evidence report for the distributor (subject, summary, observed evidence, estimated conclusions, requested action, consent footer), and downloads: report (Markdown), findings (CSV), street timeline (CSV).

The header always shows **Gemini connected** or **Offline mode**, and **Synthetic demo data** or **Real data**.

## 3D street digital twin

The street, rebuilt in 3D from the shared timeline. Houses with solar panels sit along the power line from the transformer. Next to each house, a voltage column rises and changes colour with that home's voltage. A red glass sheet marks the 243.8 V legal limit, so any column that breaks through it is over the limit.

- **Replay the day**: press Play. The sun crosses the sky, panels glow with output, power flows back along the cable towards the transformer, and an inverter that switches off turns its ring red and shows an OFF badge.
- **After the investigation** (Step 4), a home whose inverter settings are likely too strict gets an amber ring.
- **Hover** a house for its voltage, output and status. Camera presets: Overview, Street view, Top. Drag to turn, scroll to zoom.
- **Voltage landscape** (Step 3): a 3D surface of time of day against home position and voltage, with the legal limit as a plane. The midday peak at the far end of the line shows where the street voltage breaks the limit.

Only homes with consent are drawn, the limit follows the value in Settings, and synthetic data carries a "Synthetic demo data" badge. It works offline: three.js (MIT licence) is bundled in `street3d/`, and the scene reuses the timeline already built for the session.

| | |
|---|---|
| ![3D street digital twin, street view](docs/screenshots/3d-twin.png) | ![3D voltage landscape](docs/screenshots/3d-landscape.png) |

## Screenshots

Taken at 1920x1080 in offline mode with the synthetic demo street.

| | |
|---|---|
| ![Step 1: street](docs/screenshots/1-street.png) | ![Step 2: upload](docs/screenshots/2-upload.png) |
| ![Step 3: timeline](docs/screenshots/3-timeline.png) | ![Step 4: investigate](docs/screenshots/4-investigate.png) |
| ![Step 5: reports](docs/screenshots/5-reports.png) | |

## How Google AI is used

```mermaid
flowchart LR
    A["Screenshots / CSV<br/>(any inverter brand)"] --> B["Gemini vision<br/>structured JSON"]
    B --> C["Shared 5-minute<br/>street timeline"]
    C --> D["ADK agent<br/>6 analysis tools"]
    C --> E["Rule-based engine<br/>(cross-check)"]
    D --> F["Findings:<br/>Observed vs Estimated"]
    E --> F
    F --> G["Gemini: notes in<br/>Sinhala / Tamil / English"]
    F --> H["Distributor<br/>evidence report"]
    B -.-> X[("Disk cache<br/>data/cache")]
    D -.-> X
    G -.-> X
```

| Step | Google AI | Code |
|---|---|---|
| **Reading** | Gemini vision turns any inverter app screenshot into readings and alarms, using a structured JSON schema. Values read off a chart are flagged as estimates. | `feeder/reader.py` |
| **Investigating** | A Google Agent Development Kit (ADK) agent calls six Python tools (voltage limits, street overview, trip list, neighbour snapshot, classify trip, energy loss) and writes findings. The app streams each tool call as it happens. | `feeder/agent.py`, `feeder/analysis.py` |
| **Explaining** | Gemini translates each homeowner note into simple Sinhala and Tamil, keeping the word "likely" and the safety sentence. | `feeder/reports.py` |

**Gemini is only called when a button is pressed.** Results are kept in the session, so moving between steps never calls Gemini again. Every answer is also saved in `data/cache/`, so the demo keeps working after the credits end. With no key and no cache, the app runs in **offline mode**: the rule-based engine produces the findings and screenshots get a clearly labelled sample answer.

## Quick start (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # then paste your GOOGLE_API_KEY (optional - offline mode works without it)
python scripts/make_sample_data.py
python -m pytest -q
streamlit run app.py
```

macOS / Linux: `python3.12 -m venv .venv && source .venv/bin/activate`, then the same commands (`cp` instead of `copy`). Python 3.14 also works.

The app opens at http://localhost:8501. Click **Load synthetic demo street** and follow the steps. Open the page once before recording a demo: the first visit after starting the server loads the Python libraries.

With a key, run every Gemini call once and commit the cache:

```powershell
python scripts/warm_cache.py
python scripts/warm_cache.py data/real/street1
```

Other scripts: `python scripts/run_cli.py` runs the investigation in the terminal (`--agent` for the ADK agent).

## Project layout

| File | Job | Owner |
|---|---|---|
| `app.py` | Streamlit entry point: page config, header, step router | C |
| `ui/pages.py` | One function per step, plus the sidebar and start screen | C |
| `ui/components.py` | Header, stepper, metric cards, finding cards, badges, street diagram block | C |
| `ui/charts.py` | Plotly street diagram, voltage chart, solar output chart | C |
| `ui/state.py` | Session state, cached computations, what to clear when inputs change | C |
| `ui/uploads.py` | Keeps uploaded files, reads them one by one, adds reviewed data | C |
| `ui/styles.py` | Colours and the one small stylesheet | C |
| `ui/twin.py` | Connects the app's homes, findings and limit to the 3D views | C |
| `street3d/` | 3D street digital twin (three.js scene) and Plotly voltage landscape | C |
| `.streamlit/config.toml` | Theme, 10 MB upload limit, tracebacks hidden from viewers | C |
| `feeder/reader.py` | Gemini reads screenshots; CSV parser | B |
| `feeder/agent.py` | ADK agent with 6 tools, cached, falls back to rules | B |
| `feeder/gemini.py` | Gemini calls with disk cache | B |
| `feeder/timeline.py` | Puts every home on one 5-minute clock, detects switch-offs | D |
| `feeder/analysis.py` | Detective tools + rule-based engine | D |
| `feeder/reports.py` | Homeowner notes (EN/SI/TA) and distributor report | D |
| `feeder/sample.py` | Synthetic 6-home street + demo screenshots | - |
| `scripts/` | `make_sample_data.py`, `run_cli.py`, `warm_cache.py` | - |
| `tests/` | Detective logic, helpers, agent wrapper, and an end-to-end walk through all 5 steps (Streamlit AppTest) | D |

Colour meaning is the same everywhere: teal = running or observed, red = switched off or street voltage, amber = warning, estimated or settings suspect, blue = AI actions, grey = neutral.

## Real data

Real household data lives only in `data/real/<street>/` (ignored by git), using the same layout as `data/sample/street_demo/` (`street.json`, `H1.csv`, `H1_alarms.csv`, `screenshots/`). Homes are codes only (H1, H2…), never names or addresses. Real streets appear in the sidebar.

## Responsible AI

- Consent per home; codes instead of names. Unticking a home's consent leaves its data out of the timeline, the investigation and the downloads.
- Never recommends changing inverter settings. Under PUCSL guidelines, settings may only be changed with the distributor's written permission.
- Causes are always **likely**; the distributor confirms on site.
- Values read off charts are flagged as estimates; findings separate **Observed** from **Estimated**.
- A rule-based engine cross-checks the AI agent.
- Sinhala and Tamil notes are reviewed by native speakers on the team before they are sent; reviewed text goes in `data/translations/<home>_<lang>.txt`.
- Synthetic data is always labelled.

## Tech

Python 3.12 · Streamlit · pandas · Plotly · three.js (bundled) · Gemini API (google-genai) · Google Agent Development Kit · pytest · built in Google Antigravity.
