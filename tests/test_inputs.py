from dataclasses import replace
from pathlib import Path

import pytest

from lbo_quick.models import Deal, Tranche, load_deal
from conftest import SAMPLE


def test_sample_and_yearly_yaml(tmp_path: Path, deal: Deal) -> None:
    assert deal.entry_ebitda == 1_500_000
    assert deal.leverage == 3.5
    path = tmp_path / "scenario.yaml"
    path.write_text(SAMPLE.read_text() + "ebitda: [1, 2, 3, 4, 5]\n")
    assert load_deal(path).ebitda == (1, 2, 3, 4, 5)


@pytest.mark.parametrize("text", ["[", "{}", "tranches: [null]", "tranches: []\nextra: 1"])
def test_bad_yaml(tmp_path: Path, text: str) -> None:
    path = tmp_path / "deal.yaml"
    path.write_text(text)
    with pytest.raises(ValueError, match="Invalid deal"):
        load_deal(path)


@pytest.mark.parametrize("key,bad", [
    ("entry_ebitda", 0), ("entry_multiple", -1), ("exit_multiple", float("nan")),
    ("exit_year", 0), ("exit_year", 8), ("exit_year", True), ("sweep_rate", 1.1),
    ("fee_rate", -1), ("tax_rate", "30%"), ("ebitda_growth", -1.1), ("capex", -1),
    ("revenue", 100), ("ebitda", (1, 2)), ("dividends", -1), ("minimum_cash", None),
])
def test_invalid_assumptions(deal: Deal, key: str, bad: object) -> None:
    with pytest.raises(ValueError, match=key):
        replace(deal, **{key: bad})


@pytest.mark.parametrize("changes", [
    {"amount": 100}, {"multiple": None}, {"cash_rate": -1}, {"maturity": 0},
    {"amortisation": 2}, {"name": ""}, {"pik_rate": True},
])
def test_invalid_tranche(deal: Deal, changes: dict) -> None:
    with pytest.raises(ValueError):
        replace(deal.tranches[0], **changes)


def test_duplicate_names(deal: Deal) -> None:
    with pytest.raises(ValueError, match="unique"):
        replace(deal, tranches=(*deal.tranches, Tranche("senior", 0, 1, amount=1)))
