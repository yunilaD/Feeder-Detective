# 🔎 Feeder Detective

**Neighbours pool the data their solar inverter apps already have. Gemini reads any brand's screenshots, an AI detective compares the homes on one timeline, and it tells everyone whether the problem is the street's voltage or one inverter's settings, in Sinhala, Tamil or English.**

Built for the DevFest Sri Lanka 2026 AI Kasthiram hackathon (Sustainability track).

## The problem

At noon, many homes on one street export rooftop solar power and the street's voltage rises, most at the far end of the line. Inverters then switch off for safety, or switch off too early because their protection settings are too strict. One home looking at its own app can't tell which. **Comparing neighbours can.**

| What we see | Likely cause | Who fixes it |
|---|---|---|
| Several far-end homes switch off together, voltage above the 243.8 V reference | Street voltage too high | Electricity distributor |
| One home switches off while a neighbour at higher voltage keeps running | Inverter settings too strict | Registered installer, with the distributor's written permission |

## How it works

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

Google AI is used in three steps: **reading** (Gemini vision with structured output), **investigating** (Google ADK agent calling Python tools), and **explaining** (Gemini multilingual notes). Every Gemini answer is cached so the demo keeps working offline.

## Quick start (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          # then paste your GOOGLE_API_KEY (optional - mock mode works without it)
python scripts/make_sample_data.py
python -m pytest -q
streamlit run app.py
```

macOS / Linux: `python3.12 -m venv .venv && source .venv/bin/activate`, then the same commands (`cp` instead of `copy`).

The app opens at http://localhost:8501. Click **Load synthetic demo street**, then go through the tabs.

With a key, run every Gemini call once and commit the cache:

```powershell
python scripts/warm_cache.py
python scripts/warm_cache.py data/real/street1
```

## Project layout

| File | Job | Owner |
|---|---|---|
| `app.py` | Streamlit web app, 5 tabs | C |
| `feeder/reader.py` | Gemini reads screenshots; CSV parser | B |
| `feeder/agent.py` | ADK agent with 6 tools, cached, falls back to rules | B |
| `feeder/gemini.py` | Gemini calls with disk cache | B |
| `feeder/timeline.py` | Puts every home on one 5-minute clock, detects switch-offs | D |
| `feeder/analysis.py` | Detective tools + rule-based engine | D |
| `feeder/reports.py` | Homeowner notes (EN/SI/TA) and distributor report | D |
| `feeder/sample.py` | Synthetic 6-home street + demo screenshots | - |
| `scripts/` | `make_sample_data.py`, `run_cli.py`, `warm_cache.py` | - |
| `tests/test_analysis.py` | Detective finds the right causes on the synthetic street | D |

## Real data

Real household data lives only in `data/real/<street>/` (ignored by git), using the same layout as `data/sample/street_demo/` (`street.json`, `H1.csv`, `H1_alarms.csv`, `screenshots/`). Homes are codes only (H1, H2…), never names or addresses.

## Responsible AI

- Consent per home; codes instead of names.
- Never recommends changing inverter settings. Under PUCSL guidelines, settings may only be changed with the distributor's written permission.
- Causes are always **likely**; the distributor confirms on site.
- Values read off charts are flagged as estimates; findings separate **Observed** from **Estimated**.
- A rule-based engine cross-checks the AI agent.
- Sinhala and Tamil output reviewed by native speakers.
- Synthetic data is always labelled.

## Tech

Python 3.12 · Streamlit · pandas · Plotly · Gemini API (google-genai) · Google Agent Development Kit · pytest · built in Google Antigravity.
