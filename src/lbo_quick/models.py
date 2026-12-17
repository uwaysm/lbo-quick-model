"""Validated deal assumptions. Rates are decimals and amounts are AUD."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import yaml

Annual = float | tuple[float, ...]


def annual(value: Annual, year: int) -> float:
    """Look up a one-based forecast year or repeat a constant."""
    return value[year - 1] if isinstance(value, tuple) else value


def _number(label: str, value: float, minimum: float | None = 0) -> None:
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{label} must be at least {minimum}")


def _rate(label: str, value: float) -> None:
    _number(label, value)
    if value > 1:
        raise ValueError(f"{label} must be between 0 and 1")


def _name(value: str) -> None:
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("Provide a non-empty, single-line name")


@dataclass(frozen=True)
class Tranche:
    """Debt drawn at close, with annual rates on opening balances."""

    name: str
    cash_rate: float
    maturity: int
    multiple: float | None = None
    amount: float | None = None
    pik_rate: float = 0
    amortisation: float = 0

    def __post_init__(self) -> None:
        _name(self.name)
        if (self.multiple is None) == (self.amount is None):
            raise ValueError(f"{self.name} requires exactly one of multiple or amount")
        if self.amount is not None:
            _number("amount", self.amount)
        else:
            _number("multiple", self.multiple)
        if type(self.maturity) is not int or self.maturity < 1:
            raise ValueError("maturity must be a positive whole year")
        for key in ("cash_rate", "pik_rate", "amortisation"):
            _rate(key, getattr(self, key))

    def principal(self, ebitda: float) -> float:
        return self.amount if self.amount is not None else ebitda * self.multiple


@dataclass(frozen=True)
class Deal:
    """Entry funding, operating assumptions and exit terms."""

    name: str
    entry_ebitda: float
    entry_multiple: float
    tranches: tuple[Tranche, ...]
    exit_year: int
    exit_multiple: float
    fee_rate: float = 0
    refinancing: float = 0
    minimum_cash: float = 0
    rollover_equity: float = 0
    entry_revenue: float | None = None
    revenue_growth: float = 0
    ebitda_growth: float = 0
    revenue: tuple[float, ...] | None = None
    ebitda: tuple[float, ...] | None = None
    tax_rate: float = 0.30
    capex: Annual = 0
    change_nwc: Annual = 0
    sweep_rate: float = 0
    dividends: Annual = 0
    exit_cost_rate: float = 0

    def __post_init__(self) -> None:
        _name(self.name)
        if type(self.exit_year) is not int or not 1 <= self.exit_year <= 7:
            raise ValueError("exit_year must be a whole year from 1 to 7")
        for key in ("entry_ebitda", "entry_multiple", "exit_multiple"):
            value = getattr(self, key)
            _number(key, value)
            if value == 0:
                raise ValueError(f"{key} must be positive")
        for key in ("refinancing", "minimum_cash", "rollover_equity"):
            _number(key, getattr(self, key))
        if self.entry_revenue is not None:
            _number("entry_revenue", self.entry_revenue)
        for key in ("fee_rate", "tax_rate", "sweep_rate", "exit_cost_rate"):
            _rate(key, getattr(self, key))
        for key in ("ebitda_growth", "revenue_growth"):
            _number(key, getattr(self, key), -1)
        if not self.tranches or not all(isinstance(t, Tranche) for t in self.tranches):
            raise ValueError("Provide at least one debt tranche")
        names = {t.name.strip().casefold() for t in self.tranches}
        if len(names) != len(self.tranches):
            raise ValueError("Tranche names must be unique")
        for key in ("ebitda", "revenue", "capex", "change_nwc", "dividends"):
            values = getattr(self, key)
            if key in ("ebitda", "revenue") and values is None:
                continue
            if isinstance(values, (list, tuple)):
                if len(values) < self.exit_year:
                    raise ValueError(f"{key} must include each year through exit")
                object.__setattr__(self, key, tuple(values))
            elif key in ("ebitda", "revenue"):
                raise ValueError(f"{key} must be a list of yearly values")
            else:
                values = (values,)
            for value in values:
                _number(key, value, None if key in ("ebitda", "change_nwc") else 0)

    @property
    def leverage(self) -> float:
        return sum(t.principal(self.entry_ebitda) for t in self.tranches) / self.entry_ebitda


def load_deal(path: str | Path) -> Deal:
    """Read a local YAML mapping, rejecting unknown fields and invalid terms."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("tranches"), list):
            raise ValueError("Expected a deal with a list of tranches")
        data["tranches"] = tuple(Tranche(**terms) for terms in data["tranches"])
        return Deal(**data)
    except (yaml.YAMLError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid deal in {path} — {exc}") from exc
