"""Build a self-contained, formatted snapshot of one deal."""

from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .model import Result
from .models import annual
from .tables import Sensitivities, debt_tables, funding_table, operating_table, sponsor_table

NAVY, TEAL, INK = "16354A", "08786F", "1D3B50"
PALE, MINT, WHITE = "F2F6F8", "DDF3EF", "FFFFFF"
AUD = '"A$"#,##0;[Red]("A$"#,##0);"-"'
PERCENT = "0.0%;[Red](0.0%);0.0%"
MULTIPLE = '0.0#"x"'
YEAR = '"Year "0'


def _sheet(book: Workbook, name: str, widths: list[int], subtitle: str) -> Worksheet:
    ws = book.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.tabColor = TEAL if name in ("Summary", "Returns") else NAVY
    ws.freeze_panes = "B5"
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    _band(ws, f"LBO   /   {name}", len(widths), title=True)
    _band(ws, subtitle, len(widths), note=True)
    return ws


def _band(ws: Worksheet, text: str, width: int, *, title: bool = False, note: bool = False) -> None:
    row = ws.max_row + 1 if ws["A1"].value is not None else 1
    ws.merge_cells(start_row=row, end_row=row, start_column=1, end_column=width)
    cell = ws.cell(row, 1, text)
    cell.data_type = "s"
    cell.font = Font(name="Calibri", size=16 if title else 11, bold=not note,
                     color=INK if note else WHITE)
    cell.fill = PatternFill("solid", fgColor=PALE if note else NAVY if title else TEAL)
    cell.alignment = Alignment(vertical="center", indent=1, wrap_text=True)
    ws.row_dimensions[row].height = 34 if title or note else 23


def _row(ws: Worksheet, values: tuple | list, formats: tuple = (), *,
         header: bool = False, total: bool = False) -> None:
    row = ws.max_row + 1
    ws.row_dimensions[row].height = 21
    background = NAVY if header else MINT if total else PALE if row % 2 == 0 else WHITE
    for i, value in enumerate(values, 1):
        cell = ws.cell(row, i, None if pd.isna(value) else value)
        if isinstance(value, str):
            cell.data_type = "s"  # Keep user-supplied names literal.
        cell.fill = PatternFill("solid", fgColor=background)
        cell.font = Font(name="Calibri", size=11, bold=header or total,
                         color=WHITE if header else INK)
        cell.alignment = Alignment(vertical="center", indent=1,
                                   horizontal="left" if isinstance(value, str) else "right")
        if i <= len(formats) and formats[i-1]:
            cell.number_format = formats[i-1]


def _funding(ws: Worksheet, result: Result) -> None:
    frame = funding_table(result)
    _row(ws, list(frame.columns), header=True)
    for values in frame.itertuples(index=False, name=None):
        _row(ws, values, (None, AUD, None, AUD), total=values[0] == "Total sources")
    _row(ws, ("Sources less uses", sum(result.funding.sources.values()) - sum(result.funding.uses.values()),
              "Balance check", "Balanced" if result.funding.balanced else "Check funding"),
         (None, AUD))


def _schedule(ws: Worksheet, title: str, frame: pd.DataFrame) -> None:
    _row(ws, [title, *frame.columns], header=True)
    for label, values in frame.iterrows():
        total = label in ("EBITDA", "Closing cash", "Total debt", "Closing debt",
                          "Cash flow available for debt service", "Sponsor cash flow")
        _row(ws, [label, *values], (None,) + (AUD,) * len(values), total=total)


def _assumptions(book: Workbook, result: Result, caption: str) -> None:
    deal = result.deal
    widths = [39] + [19] * 7
    ws = _sheet(book, "Assumptions", widths, caption)
    _band(ws, "Transaction and operating inputs", len(widths))
    _row(ws, ("Assumption", "Value", "Basis"), header=True)
    inputs = [
        ("Entry EBITDA", deal.entry_ebitda, AUD, "AUD"),
        ("Entry multiple", deal.entry_multiple, MULTIPLE, "EBITDA"),
        ("Transaction fees", deal.fee_rate, PERCENT, "Entry EV"),
        ("Refinancing", deal.refinancing, AUD, "At close"),
        ("Minimum cash", deal.minimum_cash, AUD, "Maintained"),
        ("Rollover equity", deal.rollover_equity, AUD, "Pro rata"),
        ("Entry revenue", deal.entry_revenue, AUD, "Optional"),
        ("Revenue growth", deal.revenue_growth, PERCENT, "Overridden" if deal.revenue else "Annual"),
        ("EBITDA growth", deal.ebitda_growth, PERCENT, "Overridden" if deal.ebitda else "Annual"),
        ("Cash tax rate", deal.tax_rate, PERCENT, "See below"),
        ("Sweep rate", deal.sweep_rate, PERCENT, "Surplus"),
        ("Exit year", deal.exit_year, YEAR, "Year end"),
        ("Exit multiple", deal.exit_multiple, MULTIPLE, "Exit EBITDA"),
        ("Exit costs", deal.exit_cost_rate, PERCENT, "Exit EV"),
    ]
    for label, value, fmt, basis in inputs:
        _row(ws, (label, value, basis), (None, fmt))
    _band(ws, "Debt terms in sweep order", len(widths))
    _row(ws, ("Tranche", "Sizing", "Leverage", "Drawdown", "Cash rate", "PIK rate",
              "Amortisation", "Maturity"), header=True)
    for t in deal.tranches:
        amount = t.principal(deal.entry_ebitda)
        _row(ws, (t.name, "Fixed" if t.amount is not None else "Multiple",
                  amount / deal.entry_ebitda, amount, t.cash_rate, t.pik_rate, t.amortisation, t.maturity),
             (None, None, MULTIPLE, AUD, PERCENT, PERCENT, PERCENT, YEAR))
    _band(ws, "Annual assumptions", len(widths))
    years = range(1, deal.exit_year + 1)
    _row(ws, ["AUD", *(f"Year {year}" for year in years)], header=True)
    for label, values in [("Revenue override", deal.revenue), ("EBITDA override", deal.ebitda),
                          ("Maintenance capex", deal.capex), ("Change in NWC", deal.change_nwc),
                          ("Requested dividends", deal.dividends)]:
        if values is not None:
            _row(ws, [label, *(annual(values, year) for year in years)], (None,) + (AUD,) * len(years))
    _band(ws, "Cash taxes apply to positive EBITDA less cash interest. Positive working capital changes use cash.", 8, note=True)
    _band(ws, "Cash interest and PIK use opening balances. Amortisation uses original principal. Debt due at sale is settled from proceeds.", 8, note=True)
    _band(ws, "Retained cash above the minimum can fund obligations. Only current surplus is swept. Dividends use remaining surplus.", 8, note=True)


def _matrix(ws: Worksheet, title: str, frame: pd.DataFrame, fmt: str,
            base: tuple[float, float]) -> None:
    _band(ws, title, 8)
    heading = f"{frame.index.name}  /  {frame.columns.name}"
    column_format = YEAR if frame.columns.name == "Exit year" else MULTIPLE
    _row(ws, [heading, *frame.columns], (None,) + (column_format,) * len(frame.columns), header=True)
    first = ws.max_row + 1
    for index, values in frame.iterrows():
        _row(ws, [index, *values], (MULTIPLE,) + (fmt,) * len(values))
    last_col = get_column_letter(len(frame.columns) + 1)
    ws.conditional_formatting.add(f"B{first}:{last_col}{ws.max_row}", ColorScaleRule(
        start_type="min", start_color="FBE2D5", mid_type="percentile", mid_value=50,
        mid_color="F5F8FA", end_type="max", end_color="92D7C5",
    ))
    cell = ws.cell(first + frame.index.get_loc(base[0]), 2 + frame.columns.get_loc(base[1]))
    edge = Side(style="medium", color=TEAL)
    cell.border = Border(left=edge, right=edge, top=edge, bottom=edge)


def workbook_bytes(result: Result, tables: Sensitivities | None = None) -> bytes:
    """Render all seven sheets in memory for file or browser download."""
    book = Workbook()
    book.remove(book.active)
    deal = result.deal
    tables = tables or Sensitivities.calculate(result)
    last = result.years[-1]
    caption = f"{deal.name}   /   AUD   /   Exit in year {deal.exit_year}"
    if result.default:
        caption += "   /   PAYMENT SHORTFALL — indicative only, returns unavailable"
    widths = [37, 23, 35, 23]
    ws = _sheet(book, "Summary", widths, caption)
    _band(ws, "Transaction overview", 4)
    _row(ws, ("Entry EBITDA", deal.entry_ebitda, "Exit EBITDA", last.ebitda), (None, AUD, None, AUD))
    _row(ws, ("Entry multiple", deal.entry_multiple, "Exit multiple", deal.exit_multiple),
         (None, MULTIPLE, None, MULTIPLE))
    _row(ws, ("Entry enterprise value", deal.entry_ebitda * deal.entry_multiple, "Exit enterprise value", result.exit_ev),
         (None, AUD, None, AUD))
    _row(ws, ("Entry leverage", deal.leverage, "Exit year", deal.exit_year), (None, MULTIPLE, None, YEAR))
    _row(ws, ("Sponsor equity", result.funding.sponsor, "Exit equity value", result.exit_equity), (None, AUD, None, AUD))
    _row(ws, ("Sponsor IRR", result.irr, "Sponsor MOIC", result.moic), (None, PERCENT, None, MULTIPLE), total=True)
    _band(ws, "Sources and uses", 4)
    _funding(ws, result)
    _band(ws, "This workbook is a snapshot. Change inputs in the deal file or dashboard and export again to update the figures.", 4, note=True)
    _assumptions(book, result, caption)
    ws = _sheet(book, "Sources & Uses", widths, caption)
    _band(ws, "Funding at close", 4)
    _funding(ws, result)

    widths = [40] + [19] * max(4, len(result.years))
    ws = _sheet(book, "Operating Forecast", widths, caption)
    _band(ws, "Operating cash flow   /   expenses and repayments shown as positive deductions", len(widths))
    _schedule(ws, "AUD", operating_table(result))
    ws = _sheet(book, "Debt Schedule", widths, caption)
    _band(ws, "Closing debt equals opening debt plus drawings and PIK less repayments and sweep.", len(widths), note=True)
    for name, frame in debt_tables(result).items():
        _schedule(ws, name, frame)
    ws = _sheet(book, "Returns", widths, caption)
    _band(ws, "Sponsor distributions", len(widths))
    _schedule(ws, "AUD", sponsor_table(result))
    _band(ws, "Exit equity and sponsor returns", len(widths))
    for label, value, fmt in [
        ("Exit EBITDA", last.ebitda, AUD), ("Exit multiple", deal.exit_multiple, MULTIPLE),
        ("Exit enterprise value", result.exit_ev, AUD), ("Less exit costs", -result.exit_costs, AUD),
        ("Less debt including PIK", -last.balance, AUD), ("Add cash", last.cash, AUD),
        ("Exit equity value", result.exit_equity, AUD), ("Sponsor ownership", result.sponsor_share, PERCENT),
        ("Sponsor IRR", result.irr, PERCENT), ("Sponsor MOIC", result.moic, MULTIPLE),
    ]:
        _row(ws, (label, value), (None, fmt), total=label in ("Exit equity value", "Sponsor IRR", "Sponsor MOIC"))
    _band(ws, "Sponsor proceeds are floored at zero and shared with rollover holders. MOIC includes dividends.", len(widths), note=True)
    ws = _sheet(book, "Sensitivity", [30] + [16] * 7, caption)
    for title, pair, base in [
        ("Entry multiple × exit multiple", tables.pricing, (deal.entry_multiple, deal.exit_multiple)),
        ("Leverage × exit year", tables.timing, (deal.leverage, deal.exit_year)),
    ]:
        _matrix(ws, f"{title}   /   IRR", pair.irr, PERCENT, base)
        _matrix(ws, f"{title}   /   MOIC", pair.moic, MULTIPLE, base)
    _band(ws, "Outline marks the selected case. Blank cells indicate a shortfall, non-positive sponsor investment or missing forecast.", 8, note=True)
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()
