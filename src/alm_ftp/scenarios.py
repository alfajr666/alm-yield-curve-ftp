"""BI-Rate scenarios and the Corporate Banking vs Treasury case study (Post 2)."""

from __future__ import annotations

from typing import Callable, Dict, List

import numpy as np

from . import params
from .curves import ZeroCurve
from .ftp import (
    ftp_fixed_loan,
    loan_cashflows,
    macaulay_duration,
)


def pass_through(
    t_years,
    flat_years: float = params.PASS_THROUGH_FLAT_YEARS,
    decay_years: float = params.PASS_THROUGH_DECAY_YEARS,
) -> np.ndarray:
    """Share of a BI-Rate move reaching the zero curve at maturity t (1 up to flat_years)."""
    t = np.asarray(t_years, dtype=float)
    return np.where(t <= flat_years, 1.0, np.exp(-(t - flat_years) / decay_years))


def shock_curve(curve: ZeroCurve, d_bi_dec: float) -> ZeroCurve:
    """Shift the curve nodes by d_bi * pass_through(t): short end moves fully, long end less."""
    return curve.shifted(d_bi_dec * pass_through(curve.t_years))


def treasury_funding_rate(curve: ZeroCurve, tlp_fn: Callable) -> float:
    """Treasury's marginal funding cost (monthly nominal) at the assumed funding tenor."""
    tenor = params.TREASURY_FUNDING_TENOR_YEARS
    return float(curve.zero_nominal(tenor, 12)) + float(tlp_fn(tenor))


def run_case_study(
    curve: ZeroCurve,
    tlp_fn: Callable,
    customer_rate_dec: float,
    pool_rate_dec: float,
    shocks_bps=params.BI_SHOCKS_BPS,
    principal_idr_bn: float = params.CASE_PRINCIPAL_IDR_BN,
    maturity_years: float = params.CASE_TENOR_YEARS,
    pool_beta: float = params.POOL_BETA,
) -> Dict:
    """Year-1 margin by unit under pooled-rate FTP vs matched-maturity FTP, for BI-Rate shocks.

    The loan is a fixed-rate amortizing loan. Matched FTP is locked at origination (the loan's
    cash flows do not change). Pooled FTP re-sets each year with the bank-wide cost of funds,
    which moves by ``pool_beta`` of the BI-Rate move. Treasury funds the loan in the wholesale
    market at the Treasury funding tenor, so its cost moves with the short end (unhedged).
    """
    matched = ftp_fixed_loan("case", "annuity", maturity_years, customer_rate_dec, curve, tlp_fn)
    t, i, p = loan_cashflows("annuity", 100.0, customer_rate_dec, maturity_years)
    duration = macaulay_duration(i + p, t, curve)
    rows: List[dict] = []
    for s in shocks_bps:
        d = s / 1e4
        curve_s = shock_curve(curve, d)
        funding1 = treasury_funding_rate(curve_s, tlp_fn)
        pool1 = pool_rate_dec + pool_beta * d
        new_matched = ftp_fixed_loan(
            "case_new", "annuity", maturity_years, customer_rate_dec, curve_s, tlp_fn
        )
        bank_total = (customer_rate_dec - funding1) * principal_idr_bn
        row = {
            "shock_bps": s,
            "funding_cost_dec": funding1,
            "matched": {
                "ftp_dec": matched.ftp_rate,
                "corp_banking_margin_bn": (customer_rate_dec - matched.ftp_rate) * principal_idr_bn,
                "treasury_pnl_bn": (matched.ftp_rate - funding1) * principal_idr_bn,
                "new_loan_ftp_dec": new_matched.ftp_rate,
            },
            "pooled": {
                "ftp_dec": pool1,
                "corp_banking_margin_bn": (customer_rate_dec - pool1) * principal_idr_bn,
                "treasury_pnl_bn": (pool1 - funding1) * principal_idr_bn,
            },
            "bank_total_bn": bank_total,
        }
        rows.append(row)
    base = next(r for r in rows if r["shock_bps"] == 0)
    return {
        "principal_idr_bn": principal_idr_bn,
        "maturity_years": maturity_years,
        "customer_rate_dec": customer_rate_dec,
        "pool_rate_dec": pool_rate_dec,
        "pool_beta": pool_beta,
        "macaulay_duration_years": duration,
        "matched_decomposition": {
            "base_rate_dec": matched.base_rate,
            "tlp_dec": matched.tlp_dec,
            "ftp_dec": matched.ftp_rate,
        },
        "origination_margin_bn": {
            "pooled_corp_banking": base["pooled"]["corp_banking_margin_bn"],
            "matched_corp_banking": base["matched"]["corp_banking_margin_bn"],
            "pooled_treasury": base["pooled"]["treasury_pnl_bn"],
            "matched_treasury": base["matched"]["treasury_pnl_bn"],
        },
        "rows": rows,
    }


def hedge_carry_bn(curve: ZeroCurve, tlp_fn: Callable, duration_years: float, notional_bn: float):
    """Annual carry of a pay-fixed hedge that locks Treasury funding at the par rate for the
    loan's duration (SBN par rate used as a proxy for the swap rate: no IRS curve was sourced).

    Carry = (fixed rate paid - funding rate received) * notional; positive = cost to Treasury.
    """
    fixed = curve.par_rate(max(duration_years, 1.0))
    floating = float(curve.zero_nominal(params.TREASURY_FUNDING_TENOR_YEARS, 2))
    return (fixed - floating) * notional_bn, fixed, floating
