# LBO Quick Model

<!-- INLINE VIDEO URL -->

[![Preview of the LBO Quick Model dashboard](docs/media/demo-preview.gif)](docs/media/demo.mp4)

[▶ Watch the full demo with narration and captions (MP4, 1 min 20 sec)](docs/media/demo.mp4)

*See how a small-business buyout is paid for, how the loans are repaid, and what return the investors make when they sell.*

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-245777)
[![MIT licence](https://img.shields.io/badge/licence-MIT-00786e)](LICENSE)
[![Tests](https://github.com/uwaysm/lbo-quick-model/actions/workflows/tests.yml/badge.svg)](https://github.com/uwaysm/lbo-quick-model/actions/workflows/tests.yml)

## What it does

When a private equity firm or search fund buys a small business, it usually pays with a mix of its own money and borrowed money. This tool models that kind of deal, known as a leveraged buyout. It shows where the purchase money comes from, how the business's cash pays down the loans year by year, and what the investors get back when the business is sold. Change the purchase price, how much is borrowed, or when and for how much the business is sold, and the returns update straight away. The whole deal can be downloaded as a formatted Excel workbook.

## Why it matters

- **Answers the key question quickly.** "Can we afford to pay more, and what happens to our return if we do?" can be tested in seconds rather than rebuilding a spreadsheet.
- **Shows the trade-offs clearly.** Two tables show how returns change with the purchase price and sale price, and with the amount borrowed and the timing of the sale.
- **Easy to check.** Every repayment, interest charge and cash balance is set out year by year, so a partner or lender can follow the numbers.
- **Ready to share.** The Excel export has seven tidy sheets, from a one-page summary to the full repayment schedule.

## Screenshots

**The dashboard: headline returns, debt falling over time, and where the money comes from.**

![LBO Quick Model dashboard with returns, debt chart and sources and uses](docs/img/dashboard.png)

**The repayment schedule: each loan's interest and repayments, year by year.**

![Debt schedule for the senior and mezzanine loans](docs/img/detail.png)

**How returns change with the purchase price and the sale price.**

![Sensitivity tables for entry and exit multiples](docs/img/pricing.png)

**How returns change with the amount borrowed and the year of sale.**

![Sensitivity tables for leverage and exit year](docs/img/timing.png)

## Results at a glance

Figures from the bundled sample deal, **Swan Coastal Fire Protection Pty Ltd, a fictional Perth business**. All amounts are in Australian dollars.

| | Sample deal |
| --- | ---: |
| Purchase price | A$7.50m (5.0 times yearly earnings of A$1.5m) |
| Total funding needed, including fees and a cash reserve | A$7.85m |
| Borrowed | A$5.25m (A$3.75m senior loan, A$1.50m mezzanine loan) |
| Investors' own money | A$2.60m |
| Senior loan left after five years | A$0.15m |
| Sale value of the investors' share in year 5 | A$8.37m |
| Annual return (IRR) | 26.3% |
| Money back (MOIC) | 3.22 times the investment |

In the demo, raising the purchase price to 5.25 times earnings and selling a year earlier at 5.25 times gives a 27.7% annual return but only 2.66 times the money back.

*The sample business and all its figures are fictional and for demonstration only.*

## Key features

- **Adjust the deal:** purchase price, amount borrowed, interest rates, repayments, growth, and the year and price of the sale.
- **Where the money comes from:** a sources and uses table that always balances, with the investors' contribution worked out automatically.
- **Two loans with different terms:** a senior loan repaid first, and a mezzanine loan whose interest can partly roll up until the sale.
- **Faster repayment from spare cash:** a set share of spare cash goes to repaying the senior loan early.
- **Returns:** annual return (IRR) and money back (MOIC), with the sale value broken down step by step.
- **What-if tables:** purchase price against sale price, and amount borrowed against year of sale.
- **Formatted Excel workbook** with seven sheets.
- **Works offline** with no accounts, API keys or paid services.

---

## For developers

### Quickstart

Python 3.11 or newer. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
lbo-quick --deal deals/sample_sme_deal.yaml --out exports/lbo_model.xlsx
streamlit run app/streamlit_app.py
```

### Command line

```bash
lbo-quick --deal deals/sample_sme_deal.yaml --out exports/lbo_model.xlsx
lbo-quick --deal deals/sample_sme_deal.yaml --entry-multiple 5.5 --exit-multiple 5.0 --exit-year 4 --senior-multiple 2.0
```

The CLI prints sources and uses, each tranche's debt schedule, exit equity value, IRR and MOIC, and writes the workbook. Every assumption in the deal file can be overridden with a flag (see `lbo-quick --help`). Enter rates as decimals (0.05 for 5%).

### Deal file

[`deals/sample_sme_deal.yaml`](deals/sample_sme_deal.yaml) sets entry EBITDA and multiple, fees, minimum cash, rollover equity, the debt tranches in order of seniority (multiple or fixed amount, cash and PIK rates, amortisation, maturity), growth, tax, capex, working capital, sweep rate, dividends, and the exit year, multiple and costs.

### Modelling conventions

- Sponsor equity is the plug in sources and uses.
- Cash tax applies to positive EBITDA after cash interest.
- Mandatory amortisation is paid first; the sweep then repays tranches in order of seniority.
- Debt maturing at sale is settled from exit proceeds. A payment shortfall is flagged and suppresses returns rather than producing negative balances.
- Exit equity = exit EV − all debt (including accrued PIK) + cash − exit costs.

### Excel export

Sheets: Summary, Assumptions, Sources & Uses, Operating Forecast, Debt Schedule, Returns and Sensitivity (entry × exit multiple and leverage × exit year, IRR and MOIC).

### Project layout

```
src/lbo_quick/   models (inputs and validation), debt, model, returns, sensitivity, tables, excel, cli
app/             Streamlit dashboard
deals/           sample deal
scripts/         demo recorder and screenshot capture
tests/           pytest suite
```

### Tests and CI

```bash
pytest -q
```

45 offline tests cover sources and uses, interest, PIK and amortisation, sweep order, shortfalls, exit value, IRR and MOIC, sensitivities, the Excel workbook, the CLI and the dashboard. GitHub Actions runs them on Python 3.11 and 3.12.

### Demo video

`python scripts/record_demo.py` records the narrated walkthrough (Playwright, Piper TTS, FFmpeg) to `docs/media/demo.mp4` and `docs/media/demo-preview.gif`. `python scripts/capture_screenshots.py <app-url>` refreshes the screenshots.

## Licence

[MIT licence](LICENSE) © 2026 Uways Minty · [Project on GitHub](https://github.com/uwaysm/lbo-quick-model)
