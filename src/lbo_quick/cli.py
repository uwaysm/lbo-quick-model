"""Run a local deal with optional scenario overrides and write an Excel snapshot."""

import argparse
from dataclasses import replace
from pathlib import Path

from .excel import workbook_bytes
from .model import Result, run_model
from .models import Deal, load_deal
from .tables import aud, debt_tables, funding_table


def _scenario(args: argparse.Namespace) -> Deal:
    deal = load_deal(args.deal)
    changes = {k: v for k, v in vars(args).items() if v is not None and k in vars(deal)}
    if args.ebitda_growth is not None:
        changes["ebitda"] = None
    tranches = list(deal.tranches)
    for i, label in enumerate(("senior", "mezzanine")):
        terms = {}
        for key in ("multiple", "cash_rate", "pik_rate", "amortisation", "maturity"):
            value = getattr(args, f"{label}_{key}")
            if value is not None:
                terms[key] = value
        if terms:
            if i >= len(tranches):
                raise ValueError(f"No {label} tranche in deal")
            if "multiple" in terms:
                terms["amount"] = None
            tranches[i] = replace(tranches[i], **terms)
    return replace(deal, tranches=tuple(tranches), **changes)


def _report(result: Result) -> None:
    print(f"{result.deal.name}  |  AUD\n\nSources and uses")
    print(funding_table(result).to_string(index=False, formatters={"Funding (AUD)": aud, "Cost (AUD)": aud}, na_rep=""))
    print("Balanced" if result.funding.balanced else "Funding imbalance")
    print("\nDebt schedule")
    for name, frame in debt_tables(result).items():
        print(name)
        print(frame.to_string(float_format=aud))
    for year in result.years:
        if year.shortfall:
            print(f"WARNING — payment shortfall in year {year.year} of {aud(year.shortfall)}")
    print(f"\nExit equity value  {aud(result.exit_equity)}")
    if result.default:
        print("Indicative exit only. IRR and MOIC unavailable after payment shortfall.")
    else:
        print(f"IRR  {result.irr:.1%}    MOIC  {result.moic:.2f}x")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, epilog="Enter rates as decimals (0.05 for 5%).")
    parser.add_argument("--deal", required=True, type=Path, help="Path to a YAML deal")
    parser.add_argument("--out", type=Path, default=Path("exports/lbo_model.xlsx"))
    parser.add_argument("--exit-year", type=int)
    for option in ("entry-ebitda", "entry-multiple", "exit-multiple", "ebitda-growth",
                   "fee-rate", "exit-cost-rate", "sweep-rate", "tax-rate", "minimum-cash",
                   "capex", "change-nwc", "dividends", "refinancing", "rollover-equity"):
        parser.add_argument(f"--{option}", type=float)
    for tranche in ("senior", "mezzanine"):
        for option in ("multiple", "cash-rate", "pik-rate", "amortisation"):
            parser.add_argument(f"--{tranche}-{option}", type=float)
        parser.add_argument(f"--{tranche}-maturity", type=int)

    args = parser.parse_args()
    try:
        if args.out.suffix.lower() != ".xlsx":
            raise ValueError("Choose an .xlsx output file")
        result = run_model(_scenario(args))
        _report(result)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(workbook_bytes(result))
        print(f"\nWorkbook saved to {args.out}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
