from pathlib import Path

import pytest

from lbo_quick.models import Deal, load_deal

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "deals/sample_sme_deal.yaml"


@pytest.fixture
def deal() -> Deal:
    return load_deal(SAMPLE)
