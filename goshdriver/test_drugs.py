import logging

import polars as pl
import pytest

from goshdriver.drugs import map_caboodle_drug_names


def test_unmatched_names_and_null_are_reported_and_preserved(
    caplog: pytest.LogCaptureFixture,
) -> None:
    df = pl.DataFrame({"drug_name": ["MORPHINE 10mg", "OTHER", "OTHER", None]})

    with caplog.at_level(logging.WARNING, logger="goshdriver.drugs"):
        result = map_caboodle_drug_names(df, {r"^MORPHINE.*": "MORPHINE"})

    assert result.name == "drug_name_mapped"
    assert result.to_list() == ["MORPHINE", "OTHER", "OTHER", None]
    assert len(caplog.messages) == 1
    assert "3 Caboodle drug name(s) did not match any pattern" in caplog.messages[0]
    assert "OTHER" in caplog.messages[0]
    assert "None" in caplog.messages[0]


def test_overlapping_patterns_are_checked_against_original_names(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rules = {r"^A.*": "B", r"^AB.*": "X", r"^B.*": "C"}
    df = pl.DataFrame({"drug_name": ["AB", "A"]})

    with caplog.at_level(logging.WARNING, logger="goshdriver.drugs"):
        result = map_caboodle_drug_names(df, rules)

    assert result.to_list() == ["C", "C"]
    assert len(caplog.messages) == 1
    assert "1 Caboodle drug name(s) matched multiple patterns" in caplog.messages[0]
    assert "'AB'" in caplog.messages[0]
    assert "'A'" not in caplog.messages[0]


def test_matched_and_empty_inputs_do_not_warn(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="goshdriver.drugs"):
        rules = {r"^FENTANYL.*": "FENTANYL"}
        matched = map_caboodle_drug_names(pl.DataFrame({"drug_name": ["FENTANYL"]}), rules)
        empty = map_caboodle_drug_names(pl.DataFrame(schema={"drug_name": pl.String}), rules)

    assert not [record for record in caplog.records if record.name == "goshdriver.drugs"]
    assert matched.to_list() == ["FENTANYL"]
    assert empty.to_list() == []


def test_no_rules_reports_every_name_as_unmatched(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="goshdriver.drugs"):
        result = map_caboodle_drug_names(pl.DataFrame({"drug_name": ["A", "B"]}), {})

    assert result.to_list() == ["A", "B"]
    assert "2 Caboodle drug name(s) did not match any pattern" in caplog.messages[0]


def test_warnings_show_name_counts_in_descending_order(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rules = {r"^A": "A", r"^AB": "AB"}
    names = ["AB", "ABC", "OTHER", None, "ABC", "OTHER", "ABC", "UNKNOWN", None]

    with caplog.at_level(logging.WARNING, logger="goshdriver.drugs"):
        result = map_caboodle_drug_names(pl.DataFrame({"drug_name": names}), rules)

    assert result.to_list() == names
    assert "[('ABC', 3), ('AB', 1)]" in caplog.messages[0]
    assert "('OTHER', 2)" in caplog.messages[1]
    assert "(None, 2)" in caplog.messages[1]
    assert "('UNKNOWN', 1)" in caplog.messages[1]
    assert caplog.messages[1].index("('OTHER', 2)") < caplog.messages[1].index("('UNKNOWN', 1)")
    assert caplog.messages[1].index("(None, 2)") < caplog.messages[1].index("('UNKNOWN', 1)")
