from dataclasses import replace
from io import BytesIO
from pathlib import Path
import subprocess
import sys

from openpyxl import load_workbook
import pytest

from conftest import SAMPLE
from lbo_quick.excel import workbook_bytes
from lbo_quick.model import run_model
from lbo_quick.models import Deal
from lbo_quick.tables import aud, funding_table


def test_workbook(deal: Deal) -> None:
    result = run_model(deal)
    book = load_workbook(BytesIO(workbook_bytes(result)))
    assert book.sheetnames == [
        "Summary", "Assumptions", "Sources & Uses", "Operating Forecast",
        "Debt Schedule", "Returns", "Sensitivity",
    ]
    for sheet in book:
        assert sheet.freeze_panes
        assert sheet["A1"].font.bold and sheet["A1"].fill.patternType == "solid"
    summary = book["Summary"]
    assert "A$" in summary["B4"].number_format
    assert "%" in summary["B9"].number_format
    assert "x" in summary["D9"].number_format
    assert summary["B9"].value == pytest.approx(result.irr)
    assert summary["D9"].value == pytest.approx(result.moic)
    assert summary["D17"].value == "Balanced"
    assert book["Debt Schedule"]["C5"].value == 3_750_000
    assert book["Returns"]["G8"].value == pytest.approx(result.exit_equity)
    matrices = book["Sensitivity"]
    assert len(matrices.conditional_formatting) == 4
    for coord, expected in [("D7", result.irr), ("D14", result.moic),
                            ("F21", result.irr), ("F28", result.moic)]:
        assert matrices[coord].value == pytest.approx(expected)
        assert matrices[coord].border.left.style == "medium"


def test_shortfall_and_literal_names(deal: Deal) -> None:
    result = run_model(replace(deal, name="=1+1", capex=2_000_000, tranches=deal.tranches[:1]))
    book = load_workbook(BytesIO(workbook_bytes(result)))
    assert book["Summary"]["A2"].data_type == "s"
    assert "SHORTFALL" in book["Summary"]["A2"].value
    assert book["Summary"]["B9"].value is None
    assert funding_table(result).iloc[-1, 1] == sum(result.funding.uses.values())
    assert aud(-200_000) == "-A$200,000"


def test_cli(tmp_path: Path) -> None:
    out = tmp_path / "exports/model.xlsx"
    args = [sys.executable, "-m", "lbo_quick.cli", "--deal", str(SAMPLE), "--out", str(out)]
    process = subprocess.run(args + ["--entry-multiple", "5.5", "--exit-multiple", "5.0",
                                     "--exit-year", "4", "--senior-multiple", "2.0"],
                             capture_output=True, text=True, check=True)
    for text in ["Balanced", "Debt schedule", "Exit equity value  A$7,879,669", "17.6%", "1.91x"]:
        assert text in process.stdout
    assert load_workbook(out)["Summary"]["B8"].value == 4_115_000
    error = subprocess.run(args + ["--exit-year", "8"], capture_output=True, text=True)
    assert error.returncode == 2 and "exit_year" in error.stderr
    assert "Traceback" not in error.stderr
