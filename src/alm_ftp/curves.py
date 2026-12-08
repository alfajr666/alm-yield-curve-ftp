"""Zero-curve bootstrap, cubic-spline and Nelson-Siegel-Svensson curves.

All functions are pure. Rates are decimals, times are in years (ACT/365).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import brentq, least_squares

from . import params


def compounding_to_cc(rate_dec: np.ndarray, periods_per_year: int) -> np.ndarray:
    """Convert a nominal rate compounded m times a year to a continuous rate."""
    m = periods_per_year
    return m * np.log1p(np.asarray(rate_dec, dtype=float) / m)


def cc_to_compounding(zero_cc: np.ndarray, periods_per_year: int) -> np.ndarray:
    """Convert a continuous rate to a nominal rate compounded m times a year."""
    m = periods_per_year
    return m * np.expm1(np.asarray(zero_cc, dtype=float) / m)


def bootstrap_par_curve(
    mm_tenors_years: Sequence[float],
    mm_rates_dec: Sequence[float],
    par_tenors_years: Sequence[float],
    par_yields_dec: Sequence[float],
    freq: int = params.COUPONS_PER_YEAR,
) -> dict:
    """Bootstrap discount factors from money-market rates and par yields.

    Money-market nodes (< 1Y) use simple interest: DF = 1 / (1 + r t). Par yields (>= 1Y) are
    linearly interpolated onto the coupon grid k/freq and bootstrapped sequentially:
    DF_k = (1 - c * sum_{j<k} DF_j) / (1 + c), with c = par_yield_k / freq.
    The 6M money-market node must be supplied because it is the first coupon date.

    Returns a dict with arrays ``t_years``, ``df``, ``zero_cc``, ``par_grid_dec``.
    """
    mm_t = np.asarray(mm_tenors_years, dtype=float)
    mm_r = np.asarray(mm_rates_dec, dtype=float)
    par_t = np.asarray(par_tenors_years, dtype=float)
    par_y = np.asarray(par_yields_dec, dtype=float)
    step = 1.0 / freq
    if not np.any(np.isclose(mm_t, step)):
        raise ValueError("a money-market node at the first coupon date (6M) is required")
    if np.any(np.diff(par_t) <= 0) or par_t[0] < 1.0:
        raise ValueError("par tenors must be increasing and >= 1Y")
    n = int(round(par_t[-1] * freq))
    grid = np.arange(1, n + 1) / freq
    par_grid = np.interp(grid, par_t, par_y)
    df = np.zeros(n)
    first = int(np.argmin(np.abs(mm_t - step)))
    df[0] = 1.0 / (1.0 + mm_r[first] * step)
    for k in range(1, n):
        c = par_grid[k] / freq
        df[k] = (1.0 - c * df[:k].sum()) / (1.0 + c)
    t_all = grid.copy()
    df_all = df.copy()
    for t_i, r_i in zip(mm_t, mm_r):
        if not np.isclose(t_i, step):
            t_all = np.append(t_all, t_i)
            df_all = np.append(df_all, 1.0 / (1.0 + r_i * t_i))
    order = np.argsort(t_all)
    t_all, df_all = t_all[order], df_all[order]
    return {
        "t_years": t_all,
        "df": df_all,
        "zero_cc": -np.log(df_all) / t_all,
        "par_grid_dec": par_grid,
        "grid_years": grid,
    }


def reprice_par_bond(par_yield_dec: float, maturity_years: float, boot: dict, freq: int = 2):
    """Price (per 100 face) of a bond paying the par yield as coupon, from bootstrapped DFs.

    Must equal 100 for every maturity on the coupon grid (repricing test).
    """
    k = int(round(maturity_years * freq))
    t = np.arange(1, k + 1) / freq
    df = np.exp(np.interp(t, boot["t_years"], np.log(boot["df"])))
    c = par_yield_dec / freq
    return 100.0 * (c * df.sum() + df[-1])


def forward_rates_cc(t_years: np.ndarray, df: np.ndarray) -> np.ndarray:
    """Continuously compounded forward rate between consecutive nodes (length n-1)."""
    t = np.asarray(t_years, dtype=float)
    d = np.asarray(df, dtype=float)
    return np.log(d[:-1] / d[1:]) / np.diff(t)


def check_discount_factors(t_years: np.ndarray, df: np.ndarray) -> dict:
    """Sanity checks on a discount curve."""
    d = np.asarray(df, dtype=float)
    fwd = forward_rates_cc(t_years, d)
    return {
        "in_unit_interval": bool(np.all((d > 0.0) & (d <= 1.0))),
        "strictly_decreasing": bool(np.all(np.diff(d) < 0.0)),
        "positive_forwards": bool(np.all(fwd > 0.0)),
        "min_forward_dec": float(fwd.min()),
        "max_forward_dec": float(fwd.max()),
    }


@dataclass(frozen=True)
class ZeroCurve:
    """Continuously compounded zero curve defined on nodes.

    kind='cubic_spline': cubic spline on zero rates (bc 'natural' or 'clamped'), flat outside
    the node range. kind='nss': Nelson-Siegel-Svensson parameters in ``nss``.
    """

    t_years: np.ndarray
    zero_cc: np.ndarray
    kind: str = "cubic_spline"
    bc: str = "natural"
    nss: Optional[tuple] = None

    def zero(self, t) -> np.ndarray:
        """Continuously compounded zero rate at t (years)."""
        t_arr = np.asarray(t, dtype=float)
        tt = np.clip(t_arr, self.t_years[0], self.t_years[-1])
        if self.kind == "nss":
            if self.nss is None:
                raise ValueError("nss parameters missing")
            return nss_zero(tt, self.nss)
        bc = "natural" if self.bc == "natural" else ((1, 0.0), (1, 0.0))
        return CubicSpline(self.t_years, self.zero_cc, bc_type=bc)(tt)

    def df(self, t) -> np.ndarray:
        t_arr = np.asarray(t, dtype=float)
        return np.exp(-self.zero(t_arr) * t_arr)

    def zero_nominal(self, t, periods_per_year: int) -> np.ndarray:
        """Zero rate as nominal rate compounded m times a year (m=0 means simple)."""
        t_arr = np.asarray(t, dtype=float)
        if periods_per_year == 0:
            return (1.0 / self.df(t_arr) - 1.0) / t_arr
        return cc_to_compounding(self.zero(t_arr), periods_per_year)

    def forward_nominal(self, t1: float, t2: float, periods_per_year: int = 12) -> float:
        """Forward rate between t1 and t2 compounded m times a year."""
        f_cc = np.log(self.df(t1) / self.df(t2)) / (t2 - t1)
        return float(cc_to_compounding(f_cc, periods_per_year))

    def par_rate(self, maturity_years: float, freq: int = 2) -> float:
        """Par coupon rate for a bond of the given maturity on this curve."""
        t = np.arange(1, int(round(maturity_years * freq)) + 1) / freq
        d = self.df(t)
        return float(freq * (1.0 - d[-1]) / d.sum())

    def shifted(self, shift_dec: np.ndarray) -> "ZeroCurve":
        """New spline curve with node zero rates shifted by shift_dec (same length as nodes)."""
        return ZeroCurve(
            self.t_years, self.zero_cc + np.asarray(shift_dec), "cubic_spline", self.bc
        )


def spline_curve(t_nodes, zero_nodes, bc: str = "natural") -> ZeroCurve:
    """Build a cubic-spline zero curve through node zero rates."""
    return ZeroCurve(np.asarray(t_nodes, float), np.asarray(zero_nodes, float), "cubic_spline", bc)


def nss_zero(t, p: Sequence[float]) -> np.ndarray:
    """Nelson-Siegel-Svensson zero rate. p = (b0, b1, b2, b3, tau1, tau2)."""
    b0, b1, b2, b3, tau1, tau2 = p
    t = np.maximum(np.asarray(t, dtype=float), 1e-8)
    x1, x2 = t / tau1, t / tau2
    l1 = (1.0 - np.exp(-x1)) / x1
    l2 = (1.0 - np.exp(-x2)) / x2
    return b0 + b1 * l1 + b2 * (l1 - np.exp(-x1)) + b3 * (l2 - np.exp(-x2))


def fit_nss(t_years, zero_cc, n_starts: int = params.NSS_N_STARTS, seed: int = params.DATA_SEED):
    """Fit NSS by bounded least squares with multiple random starts.

    Optimises (b0, b1, b2, b3, tau1, ratio) with tau2 = ratio * tau1 and a small ridge penalty on
    b2, b3 (see params.py). Returns ((b0, b1, b2, b3, tau1, tau2), rmse_bps), rmse on the data.
    """
    t = np.asarray(t_years, dtype=float)
    z = np.asarray(zero_cc, dtype=float)
    lo, hi = np.array(params.NSS_LOWER), np.array(params.NSS_UPPER)

    def to_p(x):
        return (x[0], x[1], x[2], x[3], x[4], x[4] * x[5])

    def resid(x):
        fit = nss_zero(t, to_p(x)) - z
        return np.concatenate([fit, params.NSS_RIDGE * x[2:4]])

    rng = np.random.default_rng(seed)
    starts = [np.array([z[-1], z[0] - z[-1], 0.0, 0.0, 1.5, 4.0])]
    starts += [lo + rng.random(6) * (hi - lo) for _ in range(n_starts)]
    best = None
    for x0 in starts:
        x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)
        res = least_squares(resid, x0, bounds=(lo, hi), xtol=1e-12)
        if best is None or res.cost < best.cost:
            best = res
    p = to_p(best.x)
    rmse = float(np.sqrt(np.mean((nss_zero(t, p) - z) ** 2)) * 1e4)
    return tuple(float(v) for v in p), rmse


def nss_params_sane(p: Sequence[float]) -> dict:
    """Plausibility checks: positive long and short rates, taus ordered, humps moderate."""
    b0, b1, b2, b3, tau1, tau2 = p
    return {
        "long_rate_positive": bool(b0 > 0.0),
        "short_rate_positive": bool(b0 + b1 > 0.0),
        "tau_ordered_and_in_bounds": bool(
            params.NSS_LOWER[4] <= tau1 <= params.NSS_UPPER[4] and tau2 >= 1.5 * tau1 - 1e-9
        ),
        "humps_moderate": bool(abs(b2) <= 0.1 and abs(b3) <= 0.1),
    }


def rmse_bps(model: np.ndarray, target: np.ndarray) -> float:
    """Root mean squared error in basis points."""
    return float(np.sqrt(np.mean((np.asarray(model) - np.asarray(target)) ** 2)) * 1e4)


def bond_dirty_price(coupon_dec: float, cash_times_years: np.ndarray, df: np.ndarray) -> float:
    """Dirty price per 100 given remaining coupon times (years) and DFs; last time = maturity."""
    cf = np.full(len(cash_times_years), 100.0 * coupon_dec / 2.0)
    cf[-1] += 100.0
    return float(np.sum(cf * df))


def yield_from_dirty_price(coupon_dec: float, cash_times_years: np.ndarray, price: float) -> float:
    """Semi-annual yield to maturity from a dirty price, using (1+y/2)^(-2 t) discounting."""
    cf = np.full(len(cash_times_years), 100.0 * coupon_dec / 2.0)
    cf[-1] += 100.0

    def f(y: float) -> float:
        return float(np.sum(cf * (1.0 + y / 2.0) ** (-2.0 * cash_times_years)) - price)

    return float(brentq(f, 1e-6, 0.5))


def bond_cash_schedule(valuation, maturity, coupon_dec: float):
    """Remaining coupon dates, year fractions (ACT/365) and accrued interest per 100.

    Coupon dates step back six months from maturity. Returns (times_years, accrued_per_100).
    """
    import pandas as pd

    val, mat = pd.Timestamp(valuation), pd.Timestamp(maturity)
    dates = [mat]
    while dates[-1] - pd.DateOffset(months=6) > val:
        dates.append(dates[-1] - pd.DateOffset(months=6))
    prev = dates[-1] - pd.DateOffset(months=6)
    dates = sorted(dates)
    times = np.array([(d - val).days / params.IDR_DAY_COUNT_BASIS for d in dates])
    accrued = 100.0 * coupon_dec / 2.0 * (val - prev).days / (dates[0] - prev).days
    return times, float(accrued)
