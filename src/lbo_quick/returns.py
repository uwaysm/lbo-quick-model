"""Annual sponsor returns for an initial investment and subsequent proceeds."""

from collections.abc import Sequence
from math import isfinite

import numpy_financial as npf


def irr(cash_flows: Sequence[float]) -> float:
    """Annual IRR, treating a complete loss as a return of −100%."""
    if len(cash_flows) < 2 or cash_flows[0] >= 0:
        raise ValueError("IRR requires an initial investment and later cash flows")
    if not any(cash_flows[1:]):
        return -1.0
    rate = float(npf.irr(cash_flows))
    if not isfinite(rate):
        raise ValueError("No real IRR for these cash flows")
    return rate


def moic(invested: float, proceeds: float) -> float:
    """Multiple of invested capital, including any distributions."""
    if invested <= 0:
        raise ValueError("Sponsor equity must be positive")
    return proceeds / invested
