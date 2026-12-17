"""Debt waterfall in contractual order, with drawings at close only."""

from dataclasses import dataclass

from .models import Deal


@dataclass(frozen=True)
class DebtLine:
    name: str
    opening: float = 0
    drawdown: float = 0
    interest: float = 0
    pik: float = 0
    due: float = 0
    amortisation: float = 0
    sweep: float = 0

    @property
    def closing(self) -> float:
        return self.opening + self.drawdown + self.pik - self.amortisation - self.sweep


def draw(deal: Deal) -> tuple[DebtLine, ...]:
    """Draw all tranches at acquisition."""
    return tuple(DebtLine(t.name, drawdown=t.principal(deal.entry_ebitda))
                 for t in deal.tranches)


def service(
    deal: Deal, year: int, opening: tuple[DebtLine, ...], cash_flow: float, reserve: float
) -> tuple[DebtLine, ...]:
    """Pay mandatory principal, then sweep only current-year surplus by seniority."""
    terms = list(zip(deal.tranches, opening, strict=True))
    dues = []
    for tranche, last in terms:
        balance = last.closing + last.closing * tranche.pik_rate
        scheduled = tranche.principal(deal.entry_ebitda) * tranche.amortisation
        # Maturities coinciding with sale are settled in the exit bridge.
        if tranche.maturity <= year and tranche.maturity < deal.exit_year:
            scheduled = balance
        dues.append(min(scheduled, balance))

    available = max(0, reserve + cash_flow)
    sweep_left = max(0, cash_flow - sum(dues)) * deal.sweep_rate
    lines = []
    for (tranche, last), due in zip(terms, dues, strict=True):
        paid = min(available, due)
        available -= paid
        principal = last.closing
        pik = principal * tranche.pik_rate
        sweep = min(sweep_left, max(0, principal + pik - paid))
        sweep_left -= sweep
        lines.append(DebtLine(
            name=tranche.name, opening=principal, interest=principal * tranche.cash_rate,
            pik=pik, due=due, amortisation=paid, sweep=sweep,
        ))
    return tuple(lines)
