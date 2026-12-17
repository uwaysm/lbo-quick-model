"""Shared presentation tables for the dashboard, CLI and workbook."""

from dataclasses import dataclass
from itertools import zip_longest

import pandas as pd

from .model import Result
from .sensitivity import Tables, entry_exit, leverage_year


def aud(amount: float) -> str:
    return f"{'-' if amount < 0 else ''}A${abs(amount):,.0f}"


def funding_table(result: Result) -> pd.DataFrame:
    funding = result.funding
    rows = [
        (*source, *use) for source, use in zip_longest(
            funding.sources.items(), funding.uses.items(), fillvalue=("", None)
        )
    ]
    rows.append(("Total sources", sum(funding.sources.values()),
                 "Total uses", sum(funding.uses.values())))
    return pd.DataFrame(rows, columns=["Sources", "Funding (AUD)", "Uses", "Cost (AUD)"])


def _periods(result: Result) -> list[str]:
    return ["Close"] + [f"Year {y.year}" for y in result.years[1:]]


def operating_table(result: Result) -> pd.DataFrame:
    labels = {
        "Revenue": "revenue",
        "EBITDA": "ebitda",
        "Cash interest": "interest",
        "Cash taxes": "taxes",
        "Maintenance capex": "capex",
        "Change in NWC": "change_nwc",
        "Cash flow available for debt service": "cash_flow",
        "Mandatory repayments": "amortisation",
        "Cash sweep": "sweep",
        "Dividends paid": "dividends",
        "Closing cash": "cash",
        "Total debt": "balance",
        "Payment shortfall": "shortfall",
    }
    return pd.DataFrame(
        [[getattr(y, key) for y in result.years] for key in labels.values()],
        index=list(labels), columns=_periods(result),
    ).dropna(how="all")


def debt_tables(result: Result) -> dict[str, pd.DataFrame]:
    labels = {
        "Opening debt": "opening", "Drawdown": "drawdown", "Cash interest": "interest",
        "PIK accrual": "pik", "Mandatory principal due": "due",
        "Mandatory repayments": "amortisation", "Cash sweep": "sweep", "Closing debt": "closing",
    }
    return {
        tranche.name: pd.DataFrame(
            [[getattr(y.debt[i], key) for y in result.years] for key in labels.values()],
            index=list(labels), columns=_periods(result),
        )
        for i, tranche in enumerate(result.deal.tranches)
    }


def sponsor_table(result: Result) -> pd.DataFrame:
    periods = _periods(result)
    rows = {
        "Investment": [-result.funding.sponsor] + [0] * result.deal.exit_year,
        "Sponsor dividends": [y.dividends * result.sponsor_share for y in result.years],
        "Sale proceeds": [0] * result.deal.exit_year + [max(0, result.exit_equity) * result.sponsor_share],
        "Sponsor cash flow": result.cash_flows,
    }
    return pd.DataFrame(rows, index=periods).T


@dataclass(frozen=True)
class Sensitivities:
    pricing: Tables
    timing: Tables

    @classmethod
    def calculate(cls, result: Result) -> "Sensitivities":
        return cls(entry_exit(result.deal), leverage_year(result.deal))
