"""Term liquidity premium (TLP): bank funding curve minus risk-free curve."""

from __future__ import annotations

from typing import Callable, Tuple

import numpy as np


def tlp_parametric(t_years, a_dec: float, b_dec: float) -> np.ndarray:
    """TLP(t) = a + b * ln(1 + t), decimals."""
    return a_dec + b_dec * np.log1p(np.asarray(t_years, dtype=float))


def calibrate_tlp(t_years, spread_dec) -> Tuple[float, float, float]:
    """Least-squares fit of a + b ln(1+t) to funding-spread points.

    Returns (a_dec, b_dec, rmse_bps). Closed form: ordinary least squares on x = ln(1+t).
    """
    t = np.asarray(t_years, dtype=float)
    y = np.asarray(spread_dec, dtype=float)
    x = np.log1p(t)
    b, a = np.polyfit(x, y, 1)
    resid = a + b * x - y
    return float(a), float(b), float(np.sqrt(np.mean(resid**2)) * 1e4)


def tlp_from_curves(funding_rate_dec, risk_free_rate_dec) -> np.ndarray:
    """Empirical TLP: funding curve minus risk-free curve at the same tenors."""
    return np.asarray(funding_rate_dec, dtype=float) - np.asarray(risk_free_rate_dec, dtype=float)


def make_tlp_fn(a_dec: float, b_dec: float, floor_dec: float = 0.0) -> Callable:
    """Return TLP(t) with a floor (a liquidity premium is never negative)."""

    def tlp(t_years):
        return np.maximum(tlp_parametric(t_years, a_dec, b_dec), floor_dec)

    return tlp
