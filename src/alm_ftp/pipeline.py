"""End-to-end computation: processed inputs -> curves, TLP, FTP examples, case study, summary."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict

import numpy as np
import pandas as pd

from . import params
from .curves import (
    ZeroCurve,
    bond_cash_schedule,
    bond_dirty_price,
    bootstrap_par_curve,
    check_discount_factors,
    fit_nss,
    forward_rates_cc,
    nss_params_sane,
    reprice_par_bond,
    rmse_bps,
    spline_curve,
    yield_from_dirty_price,
)
from .data import bank_metric, policy_value
from .ftp import (
    ftp_casa,
    ftp_duration_approx,
    ftp_fixed_loan,
    ftp_floating_loan,
    ftp_floating_loan_wrong_base,
    ftp_term_deposit,
    loan_cashflows,
    macaulay_duration,
    pv_neutral_rate,
)
from .scenarios import hedge_carry_bn, run_case_study
from .tlp import calibrate_tlp, make_tlp_fn

DATA_GAPS_SUMMARY = [
    "GAP-01: 1M money-market tenor not retrieved; curve starts at 3M (SRBI).",
    "GAP-02: 3M node is a BI SRBI secondary-market yield whose column label was ambiguous in "
    "the retrieved text; 6M node is the 20 Nov 2026 SRBI auction yield.",
    "GAP-03: no bank-specific funding curve by tenor was found; the TLP is calibrated to the "
    "PHEI AAA fair-yield spread over IGS (all AAA issuers, 1Y-10Y, 30 Nov 2026). Below 1Y "
    "the fitted curve is extrapolated.",
    "GAP-04: IndONIA on or before 2026-11-30 not found; post-cutoff (4 Dec 2026) fixing used.",
    "GAP-05: BCA cost of funds / loan yield and BMRI/BBCA deposit rates by tenor not retrieved; "
    "BI industry rates (Aug 2026) used as customer-rate proxies.",
    "GAP-06: IGSYC taken from a broker reproduction (BCA Sekuritas), not from PHEI directly.",
    "GAP-07: BMRI NIM 3.9% (3Q26, broker note) and 4.43% (9M26, press) differ in basis; "
    "neither feeds the engine.",
]


def build_curves(inputs: Dict[str, pd.DataFrame]) -> dict:
    """Bootstrap, spline and NSS curves from validated inputs."""
    ig, mm = inputs["igsyc"], inputs["money_market"]
    boot = bootstrap_par_curve(
        mm["tenor_years"].to_numpy(),
        mm["rate_dec"].to_numpy(),
        ig["tenor_years"].to_numpy(),
        ig["par_yield_dec"].to_numpy(),
    )
    node_t = np.concatenate([mm["tenor_years"].to_numpy(), ig["tenor_years"].to_numpy()])
    node_z = np.interp(node_t, boot["t_years"], boot["zero_cc"])
    spline = spline_curve(node_t, node_z)
    p_nss, nss_rmse = fit_nss(boot["t_years"], boot["zero_cc"])
    nss_curve = ZeroCurve(node_t, node_z, "nss", nss=p_nss)
    node_par = np.concatenate([mm["rate_dec"].to_numpy(), ig["par_yield_dec"].to_numpy()])
    reprice_err_bp = [
        abs(reprice_par_bond(y, t, boot) - 100.0) / 100.0 * 1e4
        for t, y in zip(ig["tenor_years"], ig["par_yield_dec"])
    ]
    return {
        "boot": boot,
        "node_t": node_t,
        "node_z": node_z,
        "node_par": node_par,
        "spline": spline,
        "nss_curve": nss_curve,
        "nss_params": p_nss,
        "nss_rmse_bps": nss_rmse,
        "spline_rmse_bps": rmse_bps(spline.zero(boot["t_years"]), boot["zero_cc"]),
        "max_reprice_error_bp": float(max(reprice_err_bp)),
        "df_checks": check_discount_factors(boot["t_years"], boot["df"]),
    }


def fr_bond_check(inputs: Dict[str, pd.DataFrame], curve: ZeroCurve) -> list:
    """Compare quoted FR benchmark yields with yields implied by the bootstrapped curve."""
    out = []
    for r in inputs["fr_bonds"].to_dict("records"):
        times, accrued = bond_cash_schedule(r["as_of"], r["maturity_date"], r["coupon_dec"])
        model_price = bond_dirty_price(r["coupon_dec"], times, curve.df(times))
        model_yield = yield_from_dirty_price(r["coupon_dec"], times, model_price)
        out.append(
            {
                "series": r["series"],
                "coupon_dec": r["coupon_dec"],
                "maturity_date": r["maturity_date"],
                "quoted_yield_dec": r["yield_dec"],
                "model_yield_dec": model_yield,
                "diff_bps": (model_yield - r["yield_dec"]) * 1e4,
                "model_clean_price": model_price - accrued,
            }
        )
    return out


def build_tlp(inputs: Dict[str, pd.DataFrame]) -> dict:
    fs = inputs["funding_spreads"]
    a, b, rmse = calibrate_tlp(fs["tenor_years"], fs["funding_spread_bps"] / 1e4)
    return {"a_dec": a, "b_dec": b, "rmse_bps": rmse, "fn": make_tlp_fn(a, b)}


def run_all(inputs: Dict[str, pd.DataFrame]) -> dict:
    """Compute everything the summary and notebook need."""
    cv = build_curves(inputs)
    curve = cv["spline"]
    tlp = build_tlp(inputs)
    tlp_fn = tlp["fn"]
    bank, policy = inputs["bank_metrics"], inputs["policy"]
    lending = bank_metric(bank, "INDUSTRY", "avg_lending_rate")
    td6m = bank_metric(bank, "INDUSTRY", "td_rate_6m")
    bmri_cof = bank_metric(bank, "BMRI", "cost_of_funds")
    indonia, indonia_date = policy_value(policy, "IndONIA")
    bi_rate, bi_date = policy_value(policy, "BI-Rate")
    jisdor, jisdor_date = policy_value(policy, "JISDOR")

    ex = [
        ftp_fixed_loan(
            "Bullet loan, 7Y fixed",
            "bullet",
            params.BULLET_LOAN_TENOR_YEARS,
            lending,
            curve,
            tlp_fn,
        ),
        ftp_fixed_loan(
            "Amortizing loan, 7Y fixed (annuity)",
            "annuity",
            params.CASE_TENOR_YEARS,
            lending,
            curve,
            tlp_fn,
        ),
        ftp_floating_loan(
            "Floating loan, 5Y maturity, 3M repricing",
            params.FLOATING_LOAN_TENOR_YEARS,
            params.FLOATING_LOAN_REPRICING_YEARS,
            lending,
            curve,
            tlp_fn,
        ),
        ftp_term_deposit("Term deposit, 6M", params.TERM_DEPOSIT_TENOR_YEARS, td6m, curve, tlp_fn),
        ftp_casa("CASA (60% core at 2Y, rest overnight)", bmri_cof, curve, tlp_fn, indonia),
    ]
    approx = {}
    for kind in ("bullet", "annuity"):
        t, i, p = loan_cashflows(kind, 100.0, lending, params.CASE_TENOR_YEARS)
        dur = macaulay_duration(i + p, t, curve)
        fwd = ftp_fixed_loan("x", kind, params.CASE_TENOR_YEARS, lending, curve, tlp_fn)
        czr = ftp_fixed_loan(
            "x", kind, params.CASE_TENOR_YEARS, lending, curve, tlp_fn, method="cashflow_zero"
        )
        d_base, d_tlp = ftp_duration_approx(dur, curve, tlp_fn)
        approx[kind] = {
            "macaulay_duration_years": dur,
            "matched_forward_ftp_dec": fwd.ftp_rate,
            "matched_forward_base_dec": fwd.base_rate,
            "cashflow_zero_ftp_dec": czr.ftp_rate,
            "cashflow_zero_base_dec": czr.base_rate,
            "duration_par_approx_ftp_dec": d_base + d_tlp,
            "duration_par_approx_base_dec": d_base,
            "pv_neutral_base_dec": pv_neutral_rate(kind, params.CASE_TENOR_YEARS, curve),
        }
    wrong = ftp_floating_loan_wrong_base(params.FLOATING_LOAN_TENOR_YEARS, curve, tlp_fn)
    case = run_case_study(curve, tlp_fn, lending, bmri_cof)
    case_alt = run_case_study(curve, tlp_fn, lending, td6m)
    hedge, fixed, floating = hedge_carry_bn(
        curve, tlp_fn, case["macaulay_duration_years"], params.CASE_PRINCIPAL_IDR_BN
    )
    case["hedge"] = {
        "pay_fixed_rate_dec": fixed,
        "receive_floating_proxy_dec": floating,
        "annual_carry_cost_idr_bn": hedge,
        "swap_tenor_years": round(max(case["macaulay_duration_years"], 1.0) * 2) / 2,
    }
    return {
        "cv": cv,
        "curve": curve,
        "tlp": tlp,
        "examples": ex,
        "approx": approx,
        "floating_wrong_base_ftp_dec": wrong,
        "case": case,
        "case_pool_6m_td": case_alt,
        "fr_check": fr_bond_check(inputs, curve),
        "scalars": {
            "lending_rate_dec": lending,
            "td6m_dec": td6m,
            "bmri_cof_dec": bmri_cof,
            "indonia": (indonia, indonia_date),
            "bi_rate": (bi_rate, bi_date),
            "jisdor": (jisdor, jisdor_date),
        },
        "inputs": inputs,
    }


def _f(x):
    return float(x)


def build_summary(res: dict) -> dict:
    """Assemble the summary.json contract (ARCHITECTURE.md section 5, P1)."""
    cv, tlp, sc = res["cv"], res["tlp"], res["scalars"]
    bank = res["inputs"]["bank_metrics"]
    tenors = cv["node_t"]
    bm = lambda e, m: _f(bank_metric(bank, e, m))  # noqa: E731
    boot = cv["boot"]
    fwd = forward_rates_cc(boot["t_years"], boot["df"])
    names = ("b0", "b1", "b2", "b3", "tau1", "tau2")
    tlp_t = np.array([0.25, 0.5, 1, 2, 3, 5, 7, 10, 15, 20, 30])
    ex = []
    for r in res["examples"]:
        ex.append(
            {
                "name": r.name,
                "tenor_years": _f(r.tenor_years),
                "amortization": r.amortization,
                "ftp_rate": _f(r.ftp_rate),
                "base_rate": _f(r.base_rate),
                "tlp_bps": _f(r.tlp_dec * 1e4),
                "customer_rate": _f(r.customer_rate),
                "nim_contribution_bps": _f(r.margin_dec * 1e4),
                "side": r.side,
            }
        )
    case = res["case"]
    return {
        "project": "alm-yield-curve-ftp",
        "as_of": params.AS_OF,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "units": {"idr": "IDR bn", "usd": "USD mn", "rates": "decimal"},
        "data_gaps": DATA_GAPS_SUMMARY,
        "curve": {
            "tenors_years": [_f(t) for t in tenors],
            "par_yields": [_f(x) for x in cv["node_par"]],
            "zero_rates": [_f(x) for x in cv["node_z"]],
            "discount_factors": [_f(x) for x in np.exp(-cv["node_z"] * tenors)],
            "method": "cubic_spline",
            "zero_rate_convention": "continuously compounded, ACT/365",
            "min_forward_dec": _f(fwd.min()),
            "max_forward_dec": _f(fwd.max()),
        },
        "nss_params": {k: _f(v) for k, v in zip(names, cv["nss_params"])},
        "nss_sanity_checks": nss_params_sane(cv["nss_params"]),
        "fit_rmse_bps": _f(cv["nss_rmse_bps"]),
        "spline_interpolation_rmse_bps": _f(cv["spline_rmse_bps"]),
        "bootstrap_checks": {
            "max_par_repricing_error_bp_of_price": _f(cv["max_reprice_error_bp"]),
            **{k: (_f(v) if isinstance(v, float) else v) for k, v in cv["df_checks"].items()},
        },
        "fr_bond_check": [
            {k: (_f(v) if isinstance(v, (float, np.floating)) else v) for k, v in d.items()}
            for d in res["fr_check"]
        ],
        "tlp_curve": {
            "tenors_years": [_f(t) for t in tlp_t],
            "tlp_bps": [_f(x) for x in tlp["fn"](tlp_t) * 1e4],
            "status": "SOURCED PROXY: PHEI AAA spread over IGS, 30 Nov 2026 (S14, GAP-03)",
            "a_bps": _f(tlp["a_dec"] * 1e4),
            "b_bps": _f(tlp["b_dec"] * 1e4),
            "calibration_rmse_bps": _f(tlp["rmse_bps"]),
        },
        "ftp_examples": ex,
        "ftp_method_comparison_7y": {
            k: {kk: _f(vv) for kk, vv in v.items()} for k, v in res["approx"].items()
        },
        "floating_loan_wrong_base_ftp": _f(res["floating_wrong_base_ftp_dec"]),
        "bi_rate": {"value": _f(sc["bi_rate"][0]), "as_of": sc["bi_rate"][1]},
        "indonia": {
            "value": _f(sc["indonia"][0]),
            "as_of": sc["indonia"][1],
            "note": "post-cutoff (4 Dec 2026) fixing; none on or before 30 Nov 2026 found (GAP-04)",
        },
        "jisdor": {"value": _f(sc["jisdor"][0]), "as_of": sc["jisdor"][1]},
        "case_study": _case_json(case, res["case_pool_6m_td"]),
        "highlights": _highlights(res),
        "assumptions": {
            "casa_core_share": params.CASA_CORE_SHARE,
            "casa_core_tenor_years": params.CASA_CORE_TENOR_YEARS,
            "pass_through_flat_years": params.PASS_THROUGH_FLAT_YEARS,
            "pass_through_decay_years": params.PASS_THROUGH_DECAY_YEARS,
            "pool_beta": params.POOL_BETA,
            "treasury_funding_tenor_years": params.TREASURY_FUNDING_TENOR_YEARS,
            "floating_loan_repricing_years": params.FLOATING_LOAN_REPRICING_YEARS,
            "nss_n_starts": params.NSS_N_STARTS,
            "bi_shocks_bps": list(params.BI_SHOCKS_BPS),
        },
        "scale_reference": {
            "bmri_loans_idr_bn": bm("BMRI", "loans"),
            "bmri_third_party_funds_idr_bn": bm("BMRI", "third_party_funds"),
            "bmri_total_assets_idr_bn": bm("BMRI", "total_assets"),
            "bbca_loans_idr_bn": bm("BBCA", "loans"),
            "bbca_third_party_funds_idr_bn": bm("BBCA", "third_party_funds"),
            "bmri_casa_ratio_dec": bm("BMRI", "casa_ratio"),
            "case_loan_usd_mn": _f(case["principal_idr_bn"] * 1e3 / sc["jisdor"][0]),
            "case_loan_pct_of_bmri_loans": _f(case["principal_idr_bn"] / bm("BMRI", "loans")),
        },
        "bank_calibration": {
            "customer_loan_rate_proxy_dec": _f(sc["lending_rate_dec"]),
            "customer_loan_rate_source": "S13 industry weighted-average lending rate, Aug 2026",
            "pooled_rate_dec": _f(sc["bmri_cof_dec"]),
            "pooled_rate_source": "S10 BMRI cost of funds 3Q26 (secondary)",
            "bmri_nim_3q26_dec": _f(bank_metric(bank, "BMRI", "nim", "3Q26")),
            "bmri_nim_9m26_dec": _f(bank_metric(bank, "BMRI", "nim", "9M26")),
            "bbca_nim_9m26_dec": _f(bank_metric(bank, "BBCA", "nim", "9M26")),
        },
    }


def _case_json(case: dict, alt: dict) -> dict:
    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (np.floating, float)):
            return float(o)
        if isinstance(o, np.integer):
            return int(o)
        return o

    out = clean(case)
    out["sensitivity_pool_rate_6m_td"] = {
        "pool_rate_dec": float(alt["pool_rate_dec"]),
        "origination_margin_bn": clean(alt["origination_margin_bn"]),
        "rows": clean(alt["rows"]),
    }
    return out


def _highlights(res: dict) -> dict:
    """Derived figures quoted in the posts, so that no number is typed by hand."""
    case, alt = res["case"], res["case_pool_6m_td"]
    cv, ap = res["cv"], res["approx"]
    rows = {r["shock_bps"]: r for r in case["rows"]}
    boot = cv["boot"]
    i10 = int(np.argmin(np.abs(boot["t_years"] - 10.0)))
    float_ex = next(e for e in res["examples"] if e.amortization == "floating")
    funding0 = rows[0]["funding_cost_dec"]
    return {
        "zero_minus_par_10y_bps": _f(
            (
                2 * np.expm1(boot["zero_cc"][i10] / 2)
                - res["inputs"]["igsyc"].iloc[9]["par_yield_dec"]
            )
            * 1e4
        ),
        "amortizing_minus_bullet_ftp_bps": _f(
            (ap["annuity"]["matched_forward_ftp_dec"] - ap["bullet"]["matched_forward_ftp_dec"])
            * 1e4
        ),
        "zero_weighted_bias_annuity_bps": _f(
            (ap["annuity"]["matched_forward_base_dec"] - ap["annuity"]["cashflow_zero_base_dec"])
            * 1e4
        ),
        "zero_weighted_bias_bullet_bps": _f(
            (ap["bullet"]["matched_forward_base_dec"] - ap["bullet"]["cashflow_zero_base_dec"])
            * 1e4
        ),
        "floating_wrong_base_overstatement_bps": _f(
            (res["floating_wrong_base_ftp_dec"] - float_ex.ftp_rate) * 1e4
        ),
        "case_matched_margin_bps": _f(
            (case["customer_rate_dec"] - case["matched_decomposition"]["ftp_dec"]) * 1e4
        ),
        "case_pooled_margin_bps": _f((case["customer_rate_dec"] - case["pool_rate_dec"]) * 1e4),
        "case_pooled_margin_6m_td_pool_bps": _f(
            (alt["customer_rate_dec"] - alt["pool_rate_dec"]) * 1e4
        ),
        "case_treasury_carry_bps_matched": _f(
            (case["matched_decomposition"]["ftp_dec"] - funding0) * 1e4
        ),
        "treasury_funding_cost_dec": _f(funding0),
        "plus50_corp_banking_change_pooled_bn": _f(
            rows[50]["pooled"]["corp_banking_margin_bn"]
            - rows[0]["pooled"]["corp_banking_margin_bn"]
        ),
        "plus50_corp_banking_change_matched_bn": _f(
            rows[50]["matched"]["corp_banking_margin_bn"]
            - rows[0]["matched"]["corp_banking_margin_bn"]
        ),
        "plus50_treasury_change_pooled_bn": _f(
            rows[50]["pooled"]["treasury_pnl_bn"] - rows[0]["pooled"]["treasury_pnl_bn"]
        ),
        "plus50_treasury_change_matched_bn": _f(
            rows[50]["matched"]["treasury_pnl_bn"] - rows[0]["matched"]["treasury_pnl_bn"]
        ),
        "plus50_bank_total_change_bn": _f(rows[50]["bank_total_bn"] - rows[0]["bank_total_bn"]),
        "plus50_new_loan_ftp_change_bps": _f(
            (rows[50]["matched"]["new_loan_ftp_dec"] - rows[0]["matched"]["new_loan_ftp_dec"]) * 1e4
        ),
        "pooled_vs_matched_origination_reclass_bn": _f(
            case["origination_margin_bn"]["pooled_corp_banking"]
            - case["origination_margin_bn"]["matched_corp_banking"]
        ),
    }
