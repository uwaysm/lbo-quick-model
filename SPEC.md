# SPEC.md: LBO Quick Model

## Purpose
A leveraged buyout (LBO) model for a small or medium-sized business (SME) acquisition, aimed at search fund, private equity and boutique M&A analysts. The user enters a deal and assumptions, and the model shows how the deal is funded, how debt is repaid over the holding period, and what returns (IRR and MOIC) the equity investor earns at exit. It must be transparent: every line can be traced, and the Excel export should look like a model an analyst would build.

Portfolio project by Uways Minty.

## Stack
- Python 3.11+
- pandas for tables
- openpyxl for a formatted Excel export
- Streamlit (with Plotly for charts) for the dashboard
- PyYAML for deal files
- pytest for tests
- Optional: numpy / numpy-financial for IRR. If numpy-financial is not used, implement IRR yourself (Newton or bisection) and test it.

## Repository layout
```
pyproject.toml              # package lbo_quick, console script "lbo-quick"
.gitignore
README.md                   # minimal
LICENSE                     # MIT (already present)
AGENTS.md
SPEC.md
.github/workflows/tests.yml # pytest on Python 3.11 and 3.12, on push and pull_request
deals/sample_sme_deal.yaml  # fictional sample SME deal in AUD
src/lbo_quick/
  __init__.py
  models.py                 # typed inputs (dataclasses) and validation
  debt.py                   # tranches, interest, amortisation, cash sweep
  model.py                  # sources & uses, projections, exit, returns
  returns.py                # IRR, MOIC
  sensitivity.py            # sensitivity tables
  excel.py                  # formatted Excel export
  cli.py                    # CLI entry point
app/streamlit_app.py
tests/
```

## Sample deal (fictional, AUD)
`deals/sample_sme_deal.yaml` describes a fictional Perth business, for example "Swan Coastal Fire Protection Pty Ltd" (clearly fictional). Suggested base case:
- Entry EBITDA: A$1.5m; entry multiple 5.0x, so enterprise value A$7.5m
- Transaction fees: 2% of enterprise value (or a fixed amount)
- Senior debt: 2.5x EBITDA, interest 8.5%, amortisation 10% of original principal per year
- Mezzanine debt: 1.0x EBITDA, cash interest 6%, PIK interest 4%, bullet repayment at exit
- Minimum cash kept on the balance sheet: A$0.2m
- Operating forecast: revenue and EBITDA for each year (or EBITDA growth rate, e.g. 5% a year), cash taxes 30%, maintenance capex, change in net working capital
- Cash sweep: 75% of excess cash flow
- Exit: year 5, exit multiple 5.0x
- Sponsor equity is the plug in sources and uses.

These are defaults only; every key input must be adjustable.

## Model requirements

### 1. Sources and uses
- Uses: purchase enterprise value, transaction fees, refinancing of existing debt if any, minimum cash funded at close.
- Sources: senior debt, mezzanine debt, optional vendor finance / rollover equity, sponsor equity as the plug.
- Sources must equal uses; check and report this.

### 2. Operating projections
- Year-by-year revenue (optional), EBITDA, less cash interest, cash taxes, capex and change in net working capital, giving cash flow available for debt service.
- Allow inputs as explicit yearly values or as growth rates.

### 3. Debt tranches
- Multiple tranches: at least senior and mezzanine, designed so more tranches can be added.
- Each tranche: amount (as a multiple of EBITDA or a fixed amount), interest rate (cash and optional PIK), amortisation schedule (percentage per year or none/bullet), maturity.
- Senior ranks ahead of mezzanine for the cash sweep.
- Track opening balance, drawdown, interest, PIK accrual, mandatory amortisation, sweep repayment, closing balance for each tranche and each year.
- If cash flow is not enough to pay mandatory amortisation or interest, handle it sensibly (flag a shortfall / default rather than crash or create negative balances silently).

### 4. Cash sweep
- Excess cash after interest, taxes, capex, working capital and mandatory amortisation is used to repay debt early, by a sweep percentage (e.g. 0–100%), in order of seniority.
- Cash not swept builds up on the balance sheet.

### 5. Exit
- Exit at a chosen year (1–7 or more) and exit multiple applied to that year's EBITDA.
- Exit equity value = exit enterprise value − remaining debt (all tranches including PIK) + cash on the balance sheet.
- Optional transaction costs at exit.

### 6. Returns
- Sponsor equity cash flows: initial equity out at close, optional interim dividends, exit proceeds at the exit year.
- IRR (annual) and MOIC (exit equity value / equity invested).
- Optional returns attribution: EBITDA growth, multiple change, debt paydown.

### 7. Sensitivity tables
- Entry multiple × exit multiple: IRR and MOIC.
- Leverage (total debt / EBITDA) × exit year: IRR and MOIC.
- Tables are pandas DataFrames and appear in the dashboard and the Excel export.

### 8. Adjustable inputs
At minimum: entry multiple, leverage (debt multiples per tranche), exit year and exit multiple. Also expose EBITDA, growth, interest rates, amortisation, sweep percentage and fees.

## Interfaces

### CLI (`lbo-quick`)
```bash
lbo-quick --deal deals/sample_sme_deal.yaml --out exports/lbo_model.xlsx
lbo-quick --deal deals/sample_sme_deal.yaml --entry-multiple 5.5 --exit-multiple 5.0 --exit-year 4 --senior-multiple 2.0
```
- Prints sources and uses, the debt schedule summary, exit equity value, IRR and MOIC.
- Writes the Excel workbook (and optionally CSV tables).
- Validates inputs and gives clear error messages.

### Streamlit dashboard (`app/streamlit_app.py`)
- Sidebar inputs: entry EBITDA, entry multiple, fees, senior and mezzanine multiples, interest rates, amortisation, sweep percentage, EBITDA growth, exit year, exit multiple. Load the sample deal by default.
- Main area: KPI cards for IRR, MOIC, sponsor equity, entry and exit enterprise value; sources and uses table; operating and debt schedule by year; debt balance and cash chart over time; the two sensitivity tables (with simple colour shading); a download button for the formatted Excel workbook.
- Clean, professional look. Works offline.

### Excel export (openpyxl, formatted)
Sheets:
1. Summary: key assumptions, sources and uses, returns.
2. Assumptions.
3. Sources & Uses.
4. Operating forecast and cash flow.
5. Debt schedule by tranche.
6. Returns: cash flows, IRR, MOIC.
7. Sensitivity: entry multiple × exit multiple, and leverage × exit year (IRR and MOIC).

Formatting: title, bold headers with fill, AUD number formats, percentages with one decimal, frozen panes where useful, sensible column widths, multiples shown as "5.0x".

## Tests (pytest)
At least:
- Sources equal uses; sponsor equity plug is correct.
- Enterprise value = EBITDA × multiple.
- Interest, amortisation and PIK calculations for each tranche.
- Cash sweep order (senior before mezzanine) and sweep percentage.
- Debt never goes below zero; shortfalls are flagged.
- Exit equity value calculation.
- IRR and MOIC against known values (e.g. -100, 0, 0, 133.1 gives about 10%).
- More leverage or a higher exit multiple changes returns in the expected direction.
- Sensitivity tables have the right shape and the base case cell matches the base case returns.
- Excel export opens with openpyxl and contains the expected sheets.
- CLI smoke test.
- Deal YAML loading and validation errors.
- Optional: Streamlit AppTest loads the app without errors.

Tests must be fast and need no network.

## Acceptance criteria
- `pip install -e ".[dev]"` works and `pytest -q` passes.
- CLI and Streamlit app run offline on the sample deal.
- Excel export is formatted and includes both sensitivity tables.
- CI workflow passes on GitHub Actions.
- No secrets, emails, phone numbers or 0X Technologies figures anywhere.
