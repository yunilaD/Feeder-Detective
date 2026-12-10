"""Regression tests for the code review findings: consent, duplicate home codes, home fields kept
when the editor saves, re-uploaded files, empty review editors and callbacks that fail."""
import pandas as pd

from ui import pages, state, uploads

HOMES = [
    {"code": "H1", "position": 1, "capacity_kw": 5.0, "consent": True},
    {"code": "H2", "position": 2, "capacity_kw": 4.0, "consent": False},
    {"code": "H3", "position": 3, "capacity_kw": 5.0},  # consent not recorded: left out (privacy by default)
]
EDITOR_COLS = ["code", "position", "capacity_kw", "consent"]


def _rows(*codes: str) -> pd.DataFrame:
    return pd.DataFrame({"home": list(codes), "value": range(len(codes))})


def _editor(rows: list[list]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=EDITOR_COLS)


# ------------------------------------------------------------------ consent
def test_only_included_drops_withdrawn_unrecorded_and_removed_homes():
    out = state.only_included(_rows("H1", "H2", "H3", "H9"), HOMES)
    assert sorted(out["home"]) == ["H1"]


def test_only_included_returns_the_same_frame_when_nothing_is_dropped():
    df = _rows("H1", "H1")
    assert state.only_included(df, HOMES) is df


# ------------------------------------------------------------------ homes editor
def test_editor_round_trip_keeps_homes_unchanged():
    homes = [{**HOMES[0], "phase": "A"}, HOMES[2]]
    out, dupes = pages._homes_from_editor(pd.DataFrame(homes, columns=EDITOR_COLS), homes)
    assert out == homes
    assert dupes == []


def test_editor_skips_duplicate_codes_and_reports_them():
    out, dupes = pages._homes_from_editor(
        _editor([["H1", 1, 5.0, True], ["H2", 2, 4.0, True], ["H1", 3, 6.0, True]]), [])
    assert [h["code"] for h in out] == ["H1", "H2"]
    assert out[0]["position"] == 1
    assert dupes == ["H1"]


def test_editor_new_row_without_consent_is_not_consented():
    out, _ = pages._homes_from_editor(_editor([["H4", 4, None, None]]), [])
    assert out == [{"code": "H4", "position": 4, "capacity_kw": None, "consent": False}]


def test_editor_records_a_ticked_consent_for_an_old_home():
    out, _ = pages._homes_from_editor(_editor([["H3", 3, 5.0, True]]), [HOMES[2]])
    assert out == [{**HOMES[2], "consent": True}]


# ------------------------------------------------------------------ uploads
def test_stale_reads_finds_files_whose_bytes_changed():
    old = {"a.png": {"bytes": b"1"}, "b.png": {"bytes": b"2"}}
    new = {"a.png": {"bytes": b"1"}, "b.png": {"bytes": b"3"}, "c.png": {"bytes": b"4"}}
    assert uploads.stale_reads(old, new) == {"b.png"}


def test_rows_frame_gives_an_empty_editor_its_columns():
    df = pages._rows_frame([], pages.READING_DTYPES)
    assert df.empty
    assert list(df.columns) == list(pages.READING_COLS)


def test_rows_frame_keeps_rows_unchanged():
    rows = [{"time": "10:00", "power_kw": 1.0, "voltage_v": 240.0, "estimated": True}]
    assert pages._rows_frame(rows, pages.READING_DTYPES).to_dict("records") == rows


def test_with_time_drops_rows_without_a_time():
    df = pd.DataFrame({"time": ["10:00", None, " ", float("nan")], "power_kw": [1.0, 2.0, 3.0, 4.0]})
    assert uploads.with_time(df)["power_kw"].tolist() == [1.0]


# ------------------------------------------------------------------ callbacks
def test_safe_callback_turns_an_error_into_a_message(monkeypatch):
    seen = []
    monkeypatch.setattr(state, "remember_error", lambda where, exc: seen.append(("logged", where)))
    monkeypatch.setattr(state, "flash", lambda kind, msg: seen.append((kind, msg)))

    @state.safe_callback("test action")
    def boom() -> None:
        raise ValueError("broken")

    boom()
    assert seen[0] == ("logged", "test action")
    assert seen[1][0] == "error"
