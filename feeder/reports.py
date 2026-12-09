"""Homeowner notes (English, Sinhala, Tamil) and the distributor evidence report.

Owner: D (data and languages). Sinhala and Tamil come from Gemini and MUST be reviewed by a
native speaker. Put reviewed corrections in data/translations/<home>_<lang>.txt and they
will be used instead of the Gemini text.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from . import config, gemini

LANGS = {"en": "English", "si": "Sinhala", "ta": "Tamil"}
SAFETY_LINE = ("Please do not change any inverter settings yourself. Settings may only be changed by a "
               "registered installer with the electricity distributor's written permission.")


def homeowner_note_en(f: dict, synthetic: bool) -> str:
    home = f["home"]
    if f["cause"] == "no_trips":
        body = f"Good news: your solar system ({home}) did not switch off during the period we checked."
    elif f["cause"] == "street_voltage":
        body = (f"Your solar system ({home}) switched off {f['trip_count']} time(s) at midday. "
                "Comparing with your neighbours, the likely reason is that the voltage on your street went "
                "too high, which is common at the far end of a line when many homes export solar power. "
                "This is not a fault in your system. The electricity distributor can check and fix the "
                "street voltage. We will include your home (as a code, not your name) in one evidence report "
                "to the distributor.")
    elif f["cause"] == "inverter_settings":
        body = (f"Your solar system ({home}) switched off {f['trip_count']} time(s) while a neighbour with "
                "higher voltage kept running. The likely reason is that your inverter's protection setting is "
                "stricter than needed. A registered installer can check it, but only with the electricity "
                "distributor's written permission.")
    else:
        body = (f"Your solar system ({home}) switched off, but we do not yet have enough data from "
                "neighbours to tell why. More screenshots from nearby homes would help.")
    if f.get("kwh_lost"):
        body += f" We estimate about {f['kwh_lost']:.1f} kWh of solar energy was not produced while it was off."
    note = body + "\n\n" + SAFETY_LINE
    if synthetic:
        note = "[Synthetic demo data]\n" + note
    return note


def homeowner_note(f: dict, lang: str, synthetic: bool) -> tuple[str, str]:
    """Returns (text, source)."""
    en = homeowner_note_en(f, synthetic)
    if lang == "en":
        return en, "template"
    reviewed = config.DATA_DIR / "translations" / f"{f['home']}_{lang}.txt"
    if reviewed.exists():
        return reviewed.read_text(encoding="utf-8"), "native-speaker reviewed"
    prompt = (f"Translate this note for a Sri Lankan household into simple, polite, everyday {LANGS[lang]}. "
              "Keep home codes like H3, numbers and units (V, kWh) unchanged. Keep the meaning exact, "
              "including the word 'likely' and the safety sentence. Return only the translation.\n\n" + en)
    mock = f"[{LANGS[lang]} translation will appear here once Gemini runs - mock mode]\n\n{en}"
    return gemini.generate(prompt, kind="translate", mock=mock, temperature=0.1)


def findings_table(result: dict) -> pd.DataFrame:
    """One row per home, observed and estimated lists joined with ' | ', for CSV export."""
    rows = [{**f, "observed": " | ".join(f["observed"]), "estimated": " | ".join(f["estimated"])}
            for f in result["findings"]]
    cols = ["home", "cause", "label", "who_fixes", "trip_count", "kwh_lost", "observed", "estimated"]
    return pd.DataFrame(rows, columns=cols)


def _homes_with(result: dict, cause: str) -> list[str]:
    return [f["home"] for f in result["findings"] if f["cause"] == cause]


def _requested_action(result: dict) -> list[str]:
    """What we ask the distributor to do. Never asks anyone to change inverter settings."""
    street = _homes_with(result, "street_voltage")
    settings = _homes_with(result, "inverter_settings")
    actions = []
    if street:
        times = sorted(t["start"][11:] for t in result["trips"]
                       if t["home"] in street and t["cause"] == "street_voltage")
        when = f" between {times[0]} and {times[-1]}" if times else " around midday"
        actions.append(f"Please measure the supply voltage at {', '.join(street)}{when} and correct it "
                       "if it is above the reference band.")
    if settings:
        actions.append(f"For {', '.join(settings)}, please advise whether a registered installer may check "
                       "the inverter protection settings. No setting has been or will be changed without "
                       "your written permission.")
    if not actions:
        actions.append("No action requested at this time. We will share more data if switch-offs continue.")
    return actions


def distributor_report(result: dict, meta: dict) -> str:
    """Markdown evidence report for the distributor: subject, summary, observed evidence,
    estimated conclusions, requested action and a consent footer."""
    lim = result["limits"]
    street = meta.get("street_name")
    affected = [f["home"] for f in result["findings"] if f["cause"] in ("street_voltage", "inverter_settings")]
    lines = [
        f"# Evidence report: rooftop solar switch-offs on {street}",
        "",
        "**To:** Electricity distributor, area engineer  ",
        f"**Subject:** Request for a supply voltage check on {street} (data from {meta.get('date')})  ",
        f"**Homes affected:** {', '.join(affected) if affected else 'none'}  ",
        f"**Report generated:** {date.today().isoformat()} by Feeder Detective. Engine: {result['engine']}.",
        "",
    ]
    if meta.get("synthetic"):
        lines += ["> **SYNTHETIC DEMO DATA. Not real homes.**", ""]
    lines += [
        "## Summary", result["summary"], "",
        f"Reference band: {lim['lower_limit_v']} V to {lim['upper_limit_v']} V. {lim['source']}", "",
        "| Home | Likely cause | Switch-offs | Est. kWh lost | Who can fix it |",
        "|---|---|---|---|---|",
    ]
    for f in result["findings"]:
        lines.append(f"| {f['home']} | {f['label']} | {f['trip_count']} | {f['kwh_lost']} | {f['who_fixes']} |")

    lines += ["", "## Observed evidence", "Facts read directly from the inverter data.", ""]
    observed = [(f["home"], o) for f in result["findings"] for o in f["observed"]]
    lines += [f"- **{h}:** {o}" for h, o in observed] or ["- No switch-offs were observed."]

    lines += ["", "## Estimated conclusions", "Likely causes and energy estimates. To be checked on site.", ""]
    estimated = [(f["home"], e) for f in result["findings"] for e in f["estimated"]]
    lines += [f"- **{h}:** {e}" for h, e in estimated] or ["- None."]

    lines += ["", "## Requested action", ""] + [f"- {a}" for a in _requested_action(result)]

    lines += [
        "", "## Switch-off events", "",
        "| Trip | Start | Duration (min) | Voltage at trip (V) | Alarm | Likely cause |",
        "|---|---|---|---|---|---|",
    ]
    for t in result["trips"]:
        lines.append(f"| {t['trip_id']} | {t['start']} | {t['duration_min']} | {t['voltage_at_trip_v']} | "
                     f"{t.get('alarm') or '-'} | {t['label']} |")
    lines += [
        "", "## Consent and limitations",
        "- Every home opted in. Homes are identified by code only, never by name or address.",
        "- Causes are **likely**, based on inverter app data; they must be confirmed by on-site measurement.",
        "- Values read from screenshots may be approximate (marked as estimates).",
        "- This report does not recommend changing any inverter setting. Under PUCSL guidelines, settings may "
        "only be changed with the distributor's written permission.",
        f"- {config.TIMEZONE_NOTE}",
    ]
    return "\n".join(lines)
