"""Reprice the full deal at each sensitivity point."""

from dataclasses import dataclass, replace
from typing import Callable

import pandas as pd

from .model import run_model
from .models import Deal


@dataclass(frozen=True)
class Tables:
    irr: pd.DataFrame
    moic: pd.DataFrame


def _grid(rows: pd.Index, columns: pd.Index, scenario: Callable[[float, float], Deal]) -> Tables:
    rates = pd.DataFrame(index=rows, columns=columns, dtype=float)
    multiples = rates.copy()
    for row in rows:
        for column in columns:
            try:
                result = run_model(scenario(row, column))
            except ValueError:
                # Overfunded deals and years beyond supplied forecasts are unavailable.
                continue
            if not result.default:
                rates.at[row, column] = result.irr
                multiples.at[row, column] = result.moic
    return Tables(rates, multiples)


def _axis(base: float, label: str, minimum: float = 0.1) -> pd.Index:
    # Preserve the exact base value, including for non-round multiples.
    left = min(2, max(0, int((base - minimum) / 0.5)))
    return pd.Index([base + i * 0.5 for i in range(-left, 5 - left)], name=label)


def entry_exit(deal: Deal) -> Tables:
    """Entry vs exit multiples at the selected capital structure."""
    return _grid(
        _axis(deal.entry_multiple, "Entry"), _axis(deal.exit_multiple, "Exit"),
        lambda entry, exit_: replace(deal, entry_multiple=entry, exit_multiple=exit_),
    )


def leverage_year(deal: Deal) -> Tables:
    """Scale all tranches pro rata, adding senior debt for an ungeared base."""
    base = deal.leverage

    def scenario(leverage: float, year: int) -> Deal:
        if leverage == base:
            return replace(deal, exit_year=year)
        tranches = []
        for i, tranche in enumerate(deal.tranches):
            weight = (tranche.principal(deal.entry_ebitda) / deal.entry_ebitda / base
                      if base else float(i == 0))
            tranches.append(replace(tranche, multiple=weight * leverage, amount=None))
        return replace(deal, tranches=tuple(tranches), exit_year=year)

    return _grid(_axis(deal.leverage, "Leverage", 0),
                 pd.Index(range(1, 8), name="Exit year"), scenario)
