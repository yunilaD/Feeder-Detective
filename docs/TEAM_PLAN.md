# Team plan (deadline Thu 10 Dec, 11:59 PM - submit by 6 PM)

Rule: **the app must always run.** Pull before you start, run `python -m pytest -q` before you push.

## Roles

| | Person | Owns | Done when |
|---|---|---|---|
| A | Lead & submission | Repo, proof screenshots, submission text, final check | Every template field submitted |
| B | AI engineer | `feeder/gemini.py`, `reader.py`, `agent.py`, `scripts/warm_cache.py` | Agent findings match the rule cross-check on synthetic + real data; cache committed |
| C | App & demo | `app.py`, the 3-minute video | App runs end to end; video uploaded |
| D | Data & languages | `data/real/`, `timeline.py`, `analysis.py`, `reports.py`, tests | Real street loaded; SI/TA notes checked by native speakers |

## Sunday 6 Dec (tonight)
- [ ] A: claim Gemini credits + screenshot (date visible) -> `proof/`; share key privately with B
- [ ] A: Antigravity screenshot (agent panel + code visible) -> `proof/`
- [ ] Everyone: clone, set up `.venv` with Python 3.12, run tests and the app in mock mode
- [ ] B: put key in `.env`, run `python scripts/warm_cache.py`, check the cross-check says OK for all homes
- [ ] D: send the consent message (EN/SI/TA) to solar owners on one street

## Monday 7 Dec (LAST credit day)
- [ ] A: claim second credit window + screenshot
- [ ] B: read every real screenshot that arrived; fix `READER_PROMPT` if values are wrong
- [ ] D: build `data/real/street1/` (street.json + CSVs from reviewed readings)
- [ ] B: `python scripts/warm_cache.py data/real/street1`; commit `data/cache/`
- [ ] D: generate SI/TA notes, native speaker review -> `data/translations/H1_si.txt` etc.
- [ ] C: polish UI (labels, colours, banner, empty states)

## Tuesday 8 Dec - CHECKPOINT: end to end works by tonight
- [ ] C: architecture diagram for submission (start from README mermaid)
- [ ] B: one improvement built with the Antigravity agent
- [ ] A: draft every submission template field
- [ ] Everyone: full run-through with real (or synthetic) data

## Wednesday 9 Dec
- [ ] C: record the video (<= 3:00), upload unlisted
- [ ] A: final README; repo check (no `.env`, no real names, no `data/real/`)
- [ ] D: final language check of everything in the video

## Thursday 10 Dec
- [ ] A: submit by 6 PM with both bonus proofs and every AI tool used
- [ ] Everyone: open the submitted links from another device

## Never
- Commit `.env`, real names, addresses or `data/real/`
- Tell anyone to change inverter settings
- Say "confirmed" (always "likely")
- Show synthetic data without the label
