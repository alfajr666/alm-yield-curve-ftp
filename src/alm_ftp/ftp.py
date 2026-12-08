"""Funds transfer pricing: matched-maturity FTP for loans and deposits.

Decomposition: FTP = base rate (interest-rate risk, follows REPRICING tenor)
                   + TLP (liquidity, follows MATURITY / behavioural tenor)
                   + other adjustments.
Business-unit margin = customer rate - FTP (assets) or FTP credit - customer rate (deposits).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable, Tuple

import numpy as np
from scipy.optimize import brentq

from . import params
from .curves import ZeroCurve


@dataclass(frozen=True)
class FTPResult:
    name: str
    tenor_years: float
    amortization: str
    base_rate: float
    tlp_dec: float
    other_adj: float
    ftp_rate: float
    customer_rate: float
    side: str  # "asset" or "liability"

    @property
    def margin_dec(self) -> float:
        if self.side == "asset":
            return self.customer_rate - self.ftp_rate
        return self.ftp_rate - self.customer_rate

    def as_dict(self) -> dict:
        d = asdict(self)
        d["margin_dec"] = self.margin_dec
        return d


def loan_schedule(
    kind: str,
    principal: float,
    rate_dec: float,
    maturity_years: float,
    freq: int = params.CASE_PAYMENTS_PER_YEAR,
) -> dict:
    """Cash-flow schedule of a fixed-rate loan. kind in {'bullet', 'annuity'}.

    Returns arrays ``t_years``, ``interest``, ``principal_repaid`` and ``balance_open`` (balance
    outstanding during each period), each of length n = maturity * freq.
    """
    n = int(round(maturity_years * freq))
    t = np.arange(1, n + 1) / freq
    r = rate_dec / freq
    interest = np.zeros(n)
    repaid = np.zeros(n)
    balance_open = np.zeros(n)
    if kind == "bullet":
        balance_open[:] = principal
        interest[:] = principal * r
        repaid[-1] = principal
    elif kind == "annuity":
        pay = principal * r / (1.0 - (1.0 + r) ** (-n)) if r > 0 else principal / n
        balance = principal
        for i in range(n):
            balance_open[i] = balance
            interest[i] = balance * r
            repaid[i] = pay - interest[i]
            balance -= repaid[i]
    else:
        raise ValueError(f"unknown loan kind: {kind}")
    return {
        "t_years": t,
        "interest": interest,
        "principal_repaid": repaid,
        "balance_open": balance_open,
    }


def loan_cashflows(
    kind: str,
    principal: float,
    rate_dec: float,
    maturity_years: float,
    freq: int = params.CASE_PAYMENTS_PER_YEAR,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (t_years, interest, principal_repaid) of a fixed-rate loan."""
    s = loan_schedule(kind, principal, rate_dec, maturity_years, freq)
    return s["t_years"], s["interest"], s["principal_repaid"]


def macaulay_duration(cashflows: np.ndarray, t_years: np.ndarray, curve: ZeroCurve) -> float:
    """PV-weighted average time of the cash flows."""
    pv = cashflows * curve.df(t_years)
    return float(np.sum(pv * t_years) / np.sum(pv))


def ftp_cashflow_weighted(
    cashflows: np.ndarray,
    t_years: np.ndarray,
    curve: ZeroCurve,
    tlp_fn: Callable,
    periods_per_year: int = 12,
) -> Tuple[float, float]:
    """FTP = sum(CF_i DF_i r(t_i)) / sum(CF_i DF_i); returns (base_dec, tlp_dec).

    r(t_i) is the zero rate at t_i as a nominal rate compounded ``periods_per_year`` times.
    The same weights are applied to the TLP at each cash-flow date.
    """
    w = cashflows * curve.df(t_years)
    w = w / w.sum()
    base = float(np.sum(w * curve.zero_nominal(t_years, periods_per_year)))
    tlp = float(np.sum(w * tlp_fn(t_years)))
    return base, tlp


def ftp_duration_approx(
    duration_years: float, curve: ZeroCurve, tlp_fn: Callable, freq: int = 12
) -> Tuple[float, float]:
    """Duration-based approximation: par rate (freq payments a year) at the Macaulay duration."""
    base = curve.par_rate(duration_years, freq)
    return float(base), float(tlp_fn(duration_years))


def ftp_balance_weighted_forward(
    balance_open: np.ndarray,
    t_years: np.ndarray,
    curve: ZeroCurve,
    tlp_fn: Callable,
    freq: int = params.CASE_PAYMENTS_PER_YEAR,
) -> Tuple[float, float]:
    """Matched-maturity FTP as the balance-weighted average of period forward rates.

    base = sum(B_i DF_i f_i) / sum(B_i DF_i), f_i = freq * (DF_{i-1} / DF_i - 1), where B_i is the
    balance funded during period i. Funding each period's balance at the forward rate costs the
    same in present value as the matched strip, so Treasury is neutral at origination.
    The TLP is weighted with the same B_i DF_i at the period end t_i. Returns (base, tlp).
    """
    df = curve.df(t_years)
    df_prev = np.concatenate([[1.0], df[:-1]])
    fwd = freq * (df_prev / df - 1.0)
    w = balance_open * df
    w = w / w.sum()
    return float(np.sum(w * fwd)), float(np.sum(w * tlp_fn(t_years)))


def loan_pv(kind: str, principal: float, rate_dec: float, maturity_years: float, curve, freq=12):
    """PV of loan cash flows on the zero curve (interest + principal)."""
    t, i, p = loan_cashflows(kind, principal, rate_dec, maturity_years, freq)
    return float(np.sum((i + p) * curve.df(t)))


def pv_neutral_rate(
    kind: str, maturity_years: float, curve: ZeroCurve, freq: int = params.CASE_PAYMENTS_PER_YEAR
) -> float:
    """Loan rate c (nominal, paid freq times a year) at which PV of the loan equals its principal.

    This is the exact matched-funding base rate: funding the loan with a strip of zero-coupon
    liabilities at the risk-free curve costs exactly c. Used to validate the cash-flow-weighted
    approximation.
    """

    def f(c: float) -> float:
        return loan_pv(kind, 100.0, c, maturity_years, curve, freq) - 100.0

    return float(brentq(f, 1e-6, 0.5))


def ftp_fixed_loan(
    name: str,
    kind: str,
    maturity_years: float,
    customer_rate_dec: float,
    curve: ZeroCurve,
    tlp_fn: Callable,
    freq: int = params.CASE_PAYMENTS_PER_YEAR,
    method: str = "forward",
) -> FTPResult:
    """Matched-maturity FTP for a fixed-rate bullet or annuity loan.

    method='forward' (default): balance-weighted forward rates (exact, Treasury-neutral).
    method='cashflow_zero': FTP = sum(CF_i DF_i r(t_i)) / sum(CF_i DF_i) with zero rates r(t_i).
    """
    sch = loan_schedule(kind, 100.0, customer_rate_dec, maturity_years, freq)
    if method == "forward":
        base, tlp = ftp_balance_weighted_forward(
            sch["balance_open"], sch["t_years"], curve, tlp_fn, freq
        )
    elif method == "cashflow_zero":
        cf = sch["interest"] + sch["principal_repaid"]
        base, tlp = ftp_cashflow_weighted(cf, sch["t_years"], curve, tlp_fn, freq)
    else:
        raise ValueError(f"unknown method: {method}")
    return FTPResult(
        name, maturity_years, kind, base, tlp, 0.0, base + tlp, customer_rate_dec, "asset"
    )


def ftp_floating_loan(
    name: str,
    maturity_years: float,
    repricing_years: float,
    customer_rate_dec: float,
    curve: ZeroCurve,
    tlp_fn: Callable,
    freq: int = params.CASE_PAYMENTS_PER_YEAR,
) -> FTPResult:
    """Floating-rate loan: base rate from the REPRICING tenor, TLP from the MATURITY tenor."""
    base = float(curve.zero_nominal(repricing_years, freq))
    tlp = float(tlp_fn(maturity_years))
    return FTPResult(
        name, maturity_years, "floating", base, tlp, 0.0, base + tlp, customer_rate_dec, "asset"
    )


def ftp_floating_loan_wrong_base(
    maturity_years: float, curve: ZeroCurve, tlp_fn: Callable, freq: int = 12
) -> float:
    """Counter-example: using the maturity tenor for the base rate of a floating loan."""
    return float(curve.zero_nominal(maturity_years, freq)) + float(tlp_fn(maturity_years))


def ftp_term_deposit(
    name: str, tenor_years: float, customer_rate_dec: float, curve: ZeroCurve, tlp_fn: Callable
) -> FTPResult:
    """Term deposit FTP credit: simple-interest base at the deposit tenor plus the TLP."""
    base = float(curve.zero_nominal(tenor_years, 0))
    tlp = float(tlp_fn(tenor_years))
    return FTPResult(
        name, tenor_years, "bullet", base, tlp, 0.0, base + tlp, customer_rate_dec, "liability"
    )


def ftp_casa(
    name: str,
    customer_rate_dec: float,
    curve: ZeroCurve,
    tlp_fn: Callable,
    indonia_dec: float,
    core_share: float = params.CASA_CORE_SHARE,
    core_tenor_years: float = params.CASA_CORE_TENOR_YEARS,
) -> FTPResult:
    """CASA credit: core share at the behavioural tenor (base + TLP), rest at overnight IndONIA."""
    core_base = float(curve.zero_nominal(core_tenor_years, 12))
    core_tlp = float(tlp_fn(core_tenor_years))
    base = core_share * core_base + (1.0 - core_share) * indonia_dec
    tlp = core_share * core_tlp
    return FTPResult(
        name,
        core_tenor_years,
        "behavioural",
        base,
        tlp,
        0.0,
        base + tlp,
        customer_rate_dec,
        "liability",
    )


def nim_contribution_bps(res: FTPResult) -> float:
    """Business-unit margin in basis points."""
    return res.margin_dec * 1e4
