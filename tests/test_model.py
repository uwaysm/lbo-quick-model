from dataclasses import replace

import pytest
from pytest import approx

from lbo_quick.model import run_model, sources_and_uses
from lbo_quick.models import Deal, Tranche
from lbo_quick.returns import irr, moic
from lbo_quick.sensitivity import entry_exit, leverage_year


def test_entry_funding(deal: Deal) -> None:
    funding = sources_and_uses(deal)
    assert funding.balanced
    assert funding.uses["Purchase enterprise value"] == 7_500_000
    assert funding.uses["Transaction fees"] == 150_000
    assert sum(funding.uses.values()) == sum(funding.sources.values()) == 7_850_000
    assert funding.sponsor == 2_600_000
    with pytest.raises(ValueError, match="Sponsor equity"):
        sources_and_uses(replace(deal, entry_multiple=2))


def test_first_year_waterfall(deal: Deal) -> None:
    close, first, second, *_ = run_model(deal).years
    assert [line.drawdown for line in close.debt] == [3_750_000, 1_500_000]
    assert (first.revenue, first.ebitda) == (7_875_000, 1_575_000)
    senior, mezz = first.debt
    assert (senior.interest, senior.pik, senior.amortisation) == (318_750, 0, 375_000)
    assert (mezz.interest, mezz.pik, mezz.amortisation) == (90_000, 60_000, 0)
    assert second.debt[1].opening == mezz.closing == 1_560_000
    assert second.debt[1].pik == 62_400
    assert second.debt[0].amortisation == 375_000
    assert first.interest == 408_750
    assert first.taxes == 349_875
    assert first.cash_flow == 646_375
    assert senior.sweep == (646_375 - 375_000) * 0.75
    assert mezz.sweep == 0
    assert first.cash == 200_000 + (646_375 - 375_000) * 0.25


def test_sweep_cascades_and_stops_at_zero(deal: Deal) -> None:
    senior = replace(deal.tranches[0], amount=150_000, multiple=None, amortisation=0)
    result = run_model(replace(deal, tranches=(senior, deal.tranches[1]), sweep_rate=1))
    first = result.years[1]
    assert first.debt[0].sweep == 150_000
    assert first.debt[1].sweep == first.cash_flow - 150_000
    assert result.years[-1].balance == 0
    assert result.years[-1].cash > deal.minimum_cash
    for year in result.years:
        assert all(line.closing >= 0 for line in year.debt)


def test_explicit_forecast_and_retained_cash(deal: Deal) -> None:
    scenario = replace(deal, exit_year=2, ebitda=(2_000_000, 1_800_000),
                       revenue=(8_000_000, 9_000_000), change_nwc=(-20_000, 0),
                       capex=(30_000, 40_000), sweep_rate=0)
    _, first, second = run_model(scenario).years
    assert second.revenue == 9_000_000
    assert second.ebitda == 1_800_000
    assert second.capex == 40_000
    assert first.cash_flow == approx((2_000_000 - 408_750) * 0.7 - 10_000)
    assert first.sweep == second.sweep == 0
    assert second.cash == approx(200_000 + first.cash_flow + second.cash_flow - 750_000)


def test_maturity_and_reserve(deal: Deal) -> None:
    loan = Tranche("Vendor", 0, 2, amount=500_000)
    scenario = replace(deal, tranches=(loan,), exit_year=3, ebitda=(600_000, 0, 0),
                       capex=0, change_nwc=0, tax_rate=0, sweep_rate=0, entry_revenue=None)
    result = run_model(scenario)
    assert result.years[1].revenue is None
    assert result.years[2].amortisation == 500_000
    assert result.years[2].cash == 300_000
    assert not result.default
    earlier = run_model(replace(scenario, exit_year=2))
    assert earlier.years[-1].balance == 500_000
    assert earlier.exit_equity == 300_000


@pytest.mark.parametrize("ebitda,paid,gap", [(0, 0, 783_750), (508_750, 100_000, 275_000)])
def test_shortfall(deal: Deal, ebitda: int, paid: int, gap: int) -> None:
    result = run_model(replace(deal, exit_year=1, ebitda=(ebitda,), tax_rate=0,
                               capex=0, change_nwc=0, dividends=100))
    year = result.years[-1]
    assert year.shortfall == gap
    assert year.amortisation == paid
    assert year.balance == 5_250_000 + 60_000 - paid
    assert year.cash == deal.minimum_cash
    assert year.sweep == year.dividends == 0
    assert result.default and result.irr is None and result.moic is None


def test_exit_and_sponsor_distributions(deal: Deal) -> None:
    vendor = Tranche("Vendor", 0.05, 5, amount=200_000)
    terms = replace(deal, tranches=(*deal.tranches, vendor), refinancing=100_000,
                    rollover_equity=500_000, exit_cost_rate=0.02, dividends=(50_000, 0, 0, 0, 0))
    result = run_model(terms)
    assert result.funding.sponsor == 2_000_000
    assert result.sponsor_share == 0.8
    last = result.years[-1]
    assert result.exit_ev == approx(1_500_000 * 1.05**5 * 5)
    assert result.exit_costs == result.exit_ev * 0.02
    assert result.exit_equity == approx(result.exit_ev * 0.98 - last.balance + last.cash)
    assert result.cash_flows == approx((-2_000_000, 40_000, 0, 0, 0, 0.8 * result.exit_equity))
    assert result.moic == approx((result.exit_equity * 0.8 + 40_000) / 2_000_000)
    assert sum(cf / (1 + result.irr)**i for i, cf in enumerate(result.cash_flows)) == approx(0, abs=0.005)


def test_returns_and_total_loss(deal: Deal) -> None:
    assert irr([-100, 0, 0, 133.1]) == approx(0.10)
    assert moic(100, 133.1) == approx(1.331)
    with pytest.raises(ValueError):
        moic(0, 100)
    with pytest.raises(ValueError):
        irr([10, 20])
    result = run_model(replace(deal, exit_year=1, exit_multiple=1))
    assert result.exit_equity < 0
    assert result.irr == -1 and result.moic == 0


def test_sensitivity_base_and_direction(deal: Deal) -> None:
    result = run_model(deal)
    assert result.exit_equity == approx(8_366_827.68, abs=0.01)
    assert result.irr == approx(0.263332)
    assert result.moic == approx(3.218011)
    price, leverage = entry_exit(deal), leverage_year(deal)
    for tables, shape, row, col in [(price, (5, 5), 5, 5), (leverage, (5, 7), 3.5, 5)]:
        assert tables.irr.shape == tables.moic.shape == shape
        assert tables.irr.at[row, col] == result.irr
        assert tables.moic.at[row, col] == result.moic
    for table in (price.irr, price.moic):
        assert table.at[5, 5.5] > table.at[5, 5] > table.at[5.5, 5]
    assert leverage.irr.at[4, 5] > result.irr


def test_unavailable_scenarios_and_zero_leverage(deal: Deal) -> None:
    loan = Tranche("Senior", 0.05, 7, amount=0)
    terms = replace(deal, tranches=(loan,), exit_year=1, ebitda=(2_000_000,))
    table = leverage_year(terms).irr
    assert table.at[0, 1] == run_model(terms).irr
    assert table.at[0.5, 1] > table.at[0, 1]
    assert table[2].isna().all()
    assert entry_exit(replace(deal, entry_multiple=4)).moic.loc[3].isna().all()
