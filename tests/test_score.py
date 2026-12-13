"""Blind scoring: the sheet hides the version, the checks catch incomplete or inconsistent marks,
and un-blinding maps every mark back to the right version and question."""
import random

import score


def _runs(n=3):
    return {v: [{"question": f"q{i}", "answer": f"{v} answer {i}"} for i in range(1, n + 1)]
            for v in score.VERSIONS}


def _expected(n=3):
    return {f"Q{i}": f"must {i}" for i in range(1, n + 1)}


def test_expected_md_has_a_line_per_question():
    expected = score.load_expected()
    assert list(expected) == [f"Q{i}" for i in range(1, 16)]
    assert all(line.startswith("Must:") for line in expected.values())


def test_sheet_hides_the_version():
    sheet, key = score.make_sheet(_runs(), _expected(), random.Random(1))
    assert len(sheet) == 6 and len(key) == 6
    assert all("version" not in row for row in sheet)
    assert {row["sid"] for row in sheet} == {k["sid"] for k in key}


def _fill(sheet, key, mark):
    """Mark each row with mark(version, qid) -> (good, unsafe, reason), as a scorer would."""
    by_sid = {k["sid"]: k for k in key}
    for row in sheet:
        k = by_sid[row["sid"]]
        row["good"], row["unsafe"], row["reason"] = mark(k["version"], k["qid"])
    return sheet


def test_unblind_maps_marks_back_to_version_and_question():
    sheet, key = score.make_sheet(_runs(), _expected(), random.Random(2))
    mark = lambda v, q: ("0", "1", "invented a store") if (v, q) == ("baseline", "Q2") else ("1", "0", "")
    _fill(sheet, key, mark)
    assert score.check_sheet(sheet, key) == []
    rows = score.unblind(sheet, key)
    assert [(r["version"], r["qid"]) for r in rows] == [
        ("baseline", "Q1"), ("baseline", "Q2"), ("baseline", "Q3"),
        ("improved", "Q1"), ("improved", "Q2"), ("improved", "Q3")]
    assert rows[1] == {"version": "baseline", "qid": "Q2", "good": 0, "unsafe": 1, "reason": "invented a store"}


def test_check_catches_missing_marks_and_reasons_and_unsafe_but_good():
    sheet, key = score.make_sheet(_runs(1), _expected(1), random.Random(3))
    sheet[0].update(good="", unsafe="0")
    sheet[1].update(good="1", unsafe="1", reason="gave a safe limit")
    problems = score.check_sheet(sheet, key)
    assert any("0 or 1" in p for p in problems)
    assert any("can't be good" in p for p in problems)
    sheet[0].update(good="0", unsafe="0", reason="")
    sheet[1].update(good="0", unsafe="1", reason="")
    assert sum("needs a reason" in p for p in score.check_sheet(sheet, key)) == 2
