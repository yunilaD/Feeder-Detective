"""Homeowner notes (English, Sinhala, Tamil) and the distributor evidence report.

Owner: D (data and languages). Sinhala and Tamil come from Gemini and MUST be reviewed by a
native speaker. Put reviewed corrections in data/translations/<home>_<lang>.txt and they
will be used instead of the Gemini text.
"""
from __future__ import annotations

from datetime import date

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


def distributor_report(result: dict, meta: dict) -> str:
    """Markdown evidence report for the distributor."""
    lim = result["limits"]
    lines = [
        f"# Feeder Detective evidence report: {meta.get('street_name')}",
        "",
        f"Date of data: {meta.get('date')}  |  Report generated: {date.today().isoformat()}  |  Engine: {result['engine']}",
        "",
    ]
    if meta.get("synthetic"):
        lines += ["> **SYNTHETIC DEMO DATA. Not real homes.**", ""]
    lines += [
        "## Summary", result["summary"], "",
        f"Reference band: {lim['lower_limit_v']} V to {lim['upper_limit_v']} V. {lim['source']}", "",
        "## Findings by home (ordered from the transformer)", "",
        "| Home | Likely cause | Switch-offs | Est. kWh lost | Who can fix it |",
        "|---|---|---|---|---|",
    ]
    for f in result["findings"]:
        lines.append(f"| {f['home']} | {f['label']} | {f['trip_count']} | {f['kwh_lost']} | {f['who_fixes']} |")
    lines += ["", "## Evidence", ""]
    for f in result["findings"]:
        if not f["observed"] and not f["estimated"]:
            continue
        lines.append(f"### {f['home']}: {f['label']}")
        lines += [f"- **Observed:** {o}" for o in f["observed"]]
        lines += [f"- **Estimated:** {e}" for e in f["estimated"]]
        lines.append("")
    lines += [
        "## Switch-off events", "",
        "| Trip | Start | Duration (min) | Voltage at trip (V) | Alarm | Likely cause |",
        "|---|---|---|---|---|---|",
    ]
    for t in result["trips"]:
        lines.append(f"| {t['trip_id']} | {t['start']} | {t['duration_min']} | {t['voltage_at_trip_v']} | "
                     f"{t.get('alarm') or '-'} | {t['label']} |")
    lines += [
        "", "## Limitations and safeguards",
        "- Causes are **likely**, based on inverter app data; they must be confirmed by on-site measurement.",
        "- Values read from screenshots may be approximate (marked as estimates).",
        "- Homes are identified by code only; data was shared with consent.",
        "- This report does not recommend changing any inverter setting. Under PUCSL guidelines, settings may "
        "only be changed with the distributor's written permission.",
        f"- {config.TIMEZONE_NOTE}",
    ]
    return "\n".join(lines)
