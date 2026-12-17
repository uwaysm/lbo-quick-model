"""Acquisition funding, operating forecast, debt service and exit proceeds."""

from dataclasses import dataclass
from math import isclose

from . import debt, returns
from .models import Deal, annual


@dataclass(frozen=True)
class Funding:
    uses: dict[str, float]
    sources: dict[str, float]
    sponsor: float

    @property
    def balanced(self) -> bool:
        return isclose(sum(self.sources.values()), sum(self.uses.values()), abs_tol=0.01)


def sources_and_uses(deal: Deal) -> Funding:
    """Plug the funding gap with sponsor equity."""
    ev = deal.entry_ebitda * deal.entry_multiple
    uses = {
        "Purchase enterprise value": ev,
        "Transaction fees": ev * deal.fee_rate,
        "Refinancing": deal.refinancing,
        "Minimum cash": deal.minimum_cash,
    }
    sources = {f"{t.name} debt": t.principal(deal.entry_ebitda) for t in deal.tranches}
    sources["Rollover equity"] = deal.rollover_equity
    sponsor = sum(uses.values()) - sum(sources.values())
    if sponsor <= 0:
        raise ValueError("Sponsor equity must be positive. Reduce debt or rollover equity.")
    sources["Sponsor equity"] = sponsor
    return Funding(uses, sources, sponsor)


@dataclass(frozen=True)
class Year:
    year: int
    revenue: float | None
    ebitda: float
    debt: tuple[debt.DebtLine, ...]
    cash: float
    interest: float = 0
    taxes: float = 0
    capex: float = 0
    change_nwc: float = 0
    cash_flow: float = 0
    amortisation: float = 0
    sweep: float = 0
    dividends: float = 0
    shortfall: float = 0

    @property
    def balance(self) -> float:
        return sum(line.closing for line in self.debt)


@dataclass(frozen=True)
class Result:
    deal: Deal
    funding: Funding
    years: tuple[Year, ...]
    exit_ev: float
    exit_costs: float
    exit_equity: float
    sponsor_share: float
    cash_flows: tuple[float, ...]
    irr: float | None
    moic: float | None

    @property
    def default(self) -> bool:
        return any(y.shortfall > 0 for y in self.years)


def _forecast(deal: Deal, last: Year) -> Year:
    year = last.year + 1
    revenue = last.revenue
    if deal.revenue is not None:
        revenue = annual(deal.revenue, year)
    elif revenue is not None:
        revenue *= 1 + deal.revenue_growth
    ebitda = (annual(deal.ebitda, year) if deal.ebitda is not None
              else last.ebitda * (1 + deal.ebitda_growth))
    interest = sum(line.closing * tranche.cash_rate
                   for line, tranche in zip(last.debt, deal.tranches, strict=True))
    taxes = max(0, ebitda - interest) * deal.tax_rate
    capex, change = annual(deal.capex, year), annual(deal.change_nwc, year)
    cash_flow = ebitda - interest - taxes - capex - change

    reserve = last.cash - deal.minimum_cash
    lines = debt.service(deal, year, last.debt, cash_flow, reserve)
    amortisation = sum(line.amortisation for line in lines)
    sweep = sum(line.sweep for line in lines)
    shortfall = max(0, sum(line.due for line in lines) - cash_flow - reserve)
    surplus = max(0, reserve + cash_flow - amortisation - sweep)
    dividends = min(annual(deal.dividends, year), surplus)
    return Year(
        year, revenue, ebitda, lines, deal.minimum_cash + surplus - dividends,
        interest, taxes, capex, change, cash_flow, amortisation, sweep, dividends,
        shortfall if shortfall > 0.005 else 0,
    )


def run_model(deal: Deal) -> Result:
    """Project through sale. After a shortfall, suppress unfinanceable returns."""
    funding = sources_and_uses(deal)
    years = [Year(0, deal.entry_revenue, deal.entry_ebitda, debt.draw(deal), deal.minimum_cash)]
    for _ in range(deal.exit_year):
        years.append(_forecast(deal, years[-1]))

    exit_year = years[-1]
    ev = exit_year.ebitda * deal.exit_multiple
    costs = max(0, ev) * deal.exit_cost_rate
    equity = ev - costs - exit_year.balance + exit_year.cash
    share = funding.sponsor / (funding.sponsor + deal.rollover_equity)
    flows = [-funding.sponsor] + [y.dividends * share for y in years[1:]]
    flows[-1] += max(0, equity) * share
    rate = multiple = None
    if not any(y.shortfall for y in years):
        rate = returns.irr(flows)
        multiple = returns.moic(funding.sponsor, sum(flows[1:]))
    return Result(deal, funding, tuple(years), ev, costs, equity, share,
                  tuple(flows), rate, multiple)
