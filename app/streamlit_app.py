"""Interactive analysis of the fictional Perth acquisition."""

from dataclasses import replace
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lbo_quick.excel import workbook_bytes
from lbo_quick.model import Result, run_model
from lbo_quick.models import Deal, Tranche, load_deal
from lbo_quick.tables import (
    Sensitivities, aud, debt_tables, funding_table, operating_table, sponsor_table,
)

ROOT = Path(__file__).resolve().parents[1]
st.set_page_config(page_title="LBO Quick Model", page_icon="📊", layout="wide")
st.html(ROOT / "app/style.css")


def rate(label: str, value: float, minimum: float = 0.0) -> float:
    return st.number_input(label + " (%)", minimum, 100.0, float(value * 100), 0.5) / 100


def loan_inputs(loan: Tranche) -> Tranche:
    with st.expander(f"{loan.name} debt"):
        multiple = st.number_input(f"{loan.name} multiple (x)", 0.0, value=loan.multiple, step=0.25)
        cash = rate(f"{loan.name} cash interest", loan.cash_rate)
        pik = rate(f"{loan.name} PIK interest", loan.pik_rate)
        amortisation = rate(f"{loan.name} amortisation", loan.amortisation)
        maturity = st.number_input(f"{loan.name} maturity (year)", 1, value=loan.maturity)
    return replace(loan, multiple=multiple, cash_rate=cash, pik_rate=pik,
                   amortisation=amortisation, maturity=maturity)


def assumptions(deal: Deal) -> Deal:
    with st.sidebar:
        st.html('<div class="brand"><span><i></i><i></i><i></i></span>LBO Quick Model</div>')
        st.caption("DEAL ASSUMPTIONS")
        with st.expander("Acquisition", expanded=True):
            ebitda = st.number_input("Entry EBITDA (A$)", 1, value=deal.entry_ebitda, step=50_000)
            entry = st.number_input("Entry multiple (x)", 0.1, value=deal.entry_multiple, step=0.25)
            fee = rate("Transaction fees", deal.fee_rate)
        with st.expander("Exit", expanded=True):
            year = st.slider("Exit year", 1, 7, deal.exit_year)
            multiple = st.number_input("Exit multiple (x)", 0.1, value=deal.exit_multiple, step=0.25)
            costs = rate("Exit costs", deal.exit_cost_rate)
        tranches = tuple(loan_inputs(t) for t in deal.tranches)
        with st.expander("Operations and cash"):
            growth = rate("EBITDA growth", deal.ebitda_growth, -100.0)
            revenue = st.number_input("Entry revenue (A$)", 0, value=deal.entry_revenue, step=100_000)
            revenue_growth = rate("Revenue growth", deal.revenue_growth, -100.0)
            taxes = rate("Cash tax rate", deal.tax_rate)
            capex = st.number_input("Annual capex (A$)", 0, value=deal.capex, step=10_000)
            nwc = st.number_input("Annual change in NWC (A$)", value=deal.change_nwc, step=10_000)
            sweep = rate("Cash sweep", deal.sweep_rate)
            dividends = st.number_input("Annual dividends (A$)", 0, value=deal.dividends, step=10_000)
        with st.expander("Other funding"):
            cash = st.number_input("Minimum cash (A$)", 0, value=deal.minimum_cash, step=10_000)
            refi = st.number_input("Refinancing (A$)", 0, value=deal.refinancing, step=10_000)
            rollover = st.number_input("Rollover equity (A$)", 0, value=deal.rollover_equity, step=10_000)
    return replace(
        deal, entry_ebitda=ebitda, entry_multiple=entry, fee_rate=fee, tranches=tranches,
        minimum_cash=cash, refinancing=refi, rollover_equity=rollover, entry_revenue=revenue,
        revenue_growth=revenue_growth, ebitda_growth=growth, tax_rate=taxes, capex=capex,
        change_nwc=nwc, sweep_rate=sweep, dividends=dividends, exit_year=year,
        exit_multiple=multiple, exit_cost_rate=costs,
    )


def chart(result: Result) -> go.Figure:
    periods = ["Close"] + [f"Yr {y.year}" for y in result.years[1:]]
    figure = go.Figure()
    for i, loan in enumerate(result.deal.tranches):
        figure.add_bar(x=periods, y=[y.debt[i].closing for y in result.years],
                       name=loan.name, marker_color=["#1F4866", "#58BBAF"][i])
    figure.add_scatter(x=periods, y=[y.cash for y in result.years], name="Cash",
                       mode="lines+markers", line=dict(color="#D48528", width=3),
                       marker=dict(size=8, line=dict(width=1.5, color="white")))
    figure.update_traces(hovertemplate="A$%{y:,.0f}<extra>%{fullData.name}</extra>")
    figure.update_layout(
        height=290, margin=dict(l=50, r=8, t=38, b=28), barmode="stack", bargap=0.47,
        plot_bgcolor="white", paper_bgcolor="white", hovermode="x unified",
        font=dict(color="#53697A", size=12), legend=dict(orientation="h", y=1.2, x=0),
        yaxis=dict(tickformat=".2~s", tickprefix="A$", gridcolor="#E4ECF0", fixedrange=True),
        xaxis=dict(fixedrange=True),
    )
    return figure


def money_table(frame: pd.DataFrame, *, funding: bool = False) -> None:
    """Render AUD columns with aligned digits and horizontal scrolling on small screens."""
    display = frame.copy()
    for col in display.select_dtypes("number"):
        display[col] = display[col].map(lambda value: aud(value) if pd.notna(value) else "")
    table = display.to_html(index=not funding, border=0, classes="finance", escape=True)
    st.html(f'<div class="sheet">{table}</div>')


def heatmap(frame: pd.DataFrame, base: tuple[float, float], fmt: str) -> None:
    """Shade available outcomes, outlining the current scenario."""
    low, high = frame.min().min(), frame.max().max()
    columns = [f"Yr {v}" if frame.columns.name == "Exit year" else f"{v:.2f}x" for v in frame.columns]
    heading = f"{frame.index.name} / {frame.columns.name}"
    rows = ["<tr><th>" + heading + "</th>" + "".join(f"<th>{v}</th>" for v in columns) + "</tr>"]
    for index, values in frame.iterrows():
        cells = [f"<th>{index:.2f}x</th>"]
        for column, value in values.items():
            opacity = 0.05 if pd.isna(value) or high == low else 0.06 + 0.45 * (value - low) / (high - low)
            label = "—" if pd.isna(value) else format(value, fmt) + ("x" if fmt == ".2f" else "")
            selected = 'class="selected"' if (index, column) == base else ""
            cells.append(f'<td {selected} style="background:rgba(42,174,151,{opacity})">{label}</td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    st.html('<div class="sheet"><table class="finance heat">' + "".join(rows) + "</table></div>")


def dashboard(result: Result) -> None:
    deal, last = result.deal, result.years[-1]
    tables = Sensitivities.calculate(result)
    title, download = st.columns([4, 1], vertical_alignment="center")
    with title:
        st.html(f'<div class="eyebrow">FICTIONAL DEAL &nbsp; / &nbsp; PERTH, WA &nbsp; / &nbsp; AUD</div>'
                f'<h1 class="company">{escape(deal.name)}</h1>')
    download.download_button("Export Excel", workbook_bytes(result, tables), "lbo_model.xlsx",
                             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             icon=":material/download:", type="primary", on_click="ignore")
    for y in result.years:
        if y.shortfall:
            st.warning(f"Year {y.year} payment shortfall of {aud(y.shortfall)}. "
                       "Exit values are indicative. Sponsor returns are unavailable.")
    metrics = [
        ("Sponsor IRR", "—" if result.default else f"{result.irr:.1%}"),
        ("Sponsor MOIC", "—" if result.default else f"{result.moic:.2f}x"),
        ("Sponsor equity", result.funding.sponsor),
        ("Entry EV", deal.entry_ebitda * deal.entry_multiple),
        ("Exit EV", result.exit_ev),
    ]
    for column, (label, value) in zip(st.columns(5), metrics):
        display = value if isinstance(value, str) else f"A${value / 1_000_000:.2f}m"
        column.metric(label, display, border=True)

    left, right = st.columns([1.7, 1])
    with left.container(border=True):
        st.markdown("**Debt and cash balances**")
        st.plotly_chart(chart(result), theme=None, config={"displayModeBar": False})
    with right.container(border=True):
        st.markdown(f"**Exit equity bridge · Year {deal.exit_year}**")
        bridge = {"Exit EBITDA": aud(last.ebitda), "Exit multiple": f"{deal.exit_multiple:.2f}x",
                  "Enterprise value": aud(result.exit_ev), "Less debt": aud(-last.balance),
                  "Add cash": aud(last.cash), "Less exit costs": aud(-result.exit_costs),
                  "Exit equity value": aud(result.exit_equity)}
        rows = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in bridge.items())
        st.html(f'<table class="finance bridge">{rows}</table>')

    funding, operations, debt, returns, sensitivities = st.tabs(
        ["Sources and uses", "Operating forecast", "Debt schedule", "Sponsor returns", "Sensitivity"]
    )
    with funding:
        money_table(funding_table(result), funding=True)
        if result.funding.balanced:
            st.caption(f"Balanced · Total sources and uses of {aud(sum(result.funding.uses.values()))} "
                       f"· Entry leverage of {deal.leverage:.2f}x EBITDA")
        else:
            st.error("Funding imbalance. Check sources and uses.")
    with operations:
        money_table(operating_table(result))
        st.caption("Expenses and repayments are deductions. Cash taxes apply to positive EBITDA less cash interest.")
    with debt:
        for name, frame in debt_tables(result).items():
            st.markdown(f"**{name} debt**")
            money_table(frame)
        st.caption("Interest accrues on opening debt. Maturities at exit are settled from sale proceeds.")
    with returns:
        money_table(sponsor_table(result))
        st.caption(f"Sponsor ownership of {result.sponsor_share:.1%}. Dividends are limited to surplus after the sweep.")
    with sensitivities:
        st.caption("The outline marks the current deal. Dashes indicate unavailable scenarios.")
        for label, pair, base in [
            ("Entry multiple × exit multiple", tables.pricing, (deal.entry_multiple, deal.exit_multiple)),
            ("Leverage × exit year", tables.timing, (deal.leverage, deal.exit_year)),
        ]:
            st.markdown(f"**{label} · IRR**")
            heatmap(pair.irr, base, ".1%")
            st.markdown(f"**{label} · MOIC**")
            heatmap(pair.moic, base, ".2f")


try:
    scenario = assumptions(load_deal(ROOT / "deals/sample_sme_deal.yaml"))
    model = run_model(scenario)
except ValueError as exc:
    st.error(str(exc))
    st.stop()
dashboard(model)
