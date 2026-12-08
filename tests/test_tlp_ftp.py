import numpy as np
import pytest

from alm_ftp import params
from alm_ftp.curves import ZeroCurve
from alm_ftp.ftp import (
    FTPResult,
    ftp_balance_weighted_forward,
    ftp_casa,
    ftp_fixed_loan,
    ftp_floating_loan,
    ftp_floating_loan_wrong_base,
    ftp_term_deposit,
    loan_schedule,
    macaulay_duration,
    pv_neutral_rate,
)
from alm_ftp.tlp import calibrate_tlp, make_tlp_fn, tlp_from_curves, tlp_parametric


@pytest.fixture
def flat():
    return ZeroCurve(np.array([0.25, 30.0]), np.array([0.05, 0.05]))


def zero_tlp(t):
    return np.zeros_like(np.asarray(t, dtype=float))


def test_tlp_parametric_golden():
    assert float(tlp_parametric(np.e - 1.0, 0.001, 0.003)) == pytest.approx(0.004)


def test_calibrate_tlp_recovers_exact_parameters():
    t = np.array([0.5, 1, 2, 5, 10])
    a, b, rmse = calibrate_tlp(t, tlp_parametric(t, 0.0007, 0.0031))
    assert a == pytest.approx(0.0007) and b == pytest.approx(0.0031) and rmse < 1e-9


def test_tlp_curve_increasing_and_nonnegative(tlp_fn):
    t = np.linspace(0.1, 30, 100)
    v = tlp_fn(t)
    assert np.all(np.diff(v) > 0) and np.all(v >= 0)


def test_tlp_from_curves_is_difference():
    assert np.allclose(tlp_from_curves([0.07, 0.08], [0.065, 0.07]), [0.005, 0.01])


def test_make_tlp_fn_floors_at_zero():
    fn = make_tlp_fn(-0.01, 0.0)
    assert float(fn(1.0)) == 0.0


def test_annuity_schedule_golden_12_months_12pct():
    s = loan_schedule("annuity", 100.0, 0.12, 1.0, 12)
    payment = s["interest"][0] + s["principal_repaid"][0]
    assert payment == pytest.approx(8.884879, abs=1e-6)
    assert s["principal_repaid"].sum() == pytest.approx(100.0)
    assert s["balance_open"][0] == 100.0
    assert s["balance_open"][-1] - s["principal_repaid"][-1] == pytest.approx(0.0, abs=1e-9)


def test_bullet_schedule_conserves_principal():
    s = loan_schedule("bullet", 100.0, 0.09, 7.0, 12)
    assert s["principal_repaid"].sum() == 100.0 and s["principal_repaid"][-1] == 100.0
    assert np.allclose(s["interest"], 0.75)


def test_pv_neutral_rate_flat_curve_equals_monthly_forward(flat):
    expected = 12 * (np.exp(0.05 / 12) - 1)
    assert pv_neutral_rate("bullet", 5.0, flat) == pytest.approx(expected, abs=1e-9)
    assert pv_neutral_rate("annuity", 5.0, flat) == pytest.approx(expected, abs=1e-9)


def test_balance_weighted_forward_equals_pv_neutral_rate_bullet(curve):
    s = loan_schedule("bullet", 100.0, 0.05, 7.0, 12)
    base, _ = ftp_balance_weighted_forward(s["balance_open"], s["t_years"], curve, zero_tlp)
    assert base == pytest.approx(pv_neutral_rate("bullet", 7.0, curve), abs=1e-10)


def test_balance_weighted_forward_equals_pv_neutral_rate_annuity(curve):
    c_star = pv_neutral_rate("annuity", 7.0, curve)
    s = loan_schedule("annuity", 100.0, c_star, 7.0, 12)
    base, _ = ftp_balance_weighted_forward(s["balance_open"], s["t_years"], curve, zero_tlp)
    assert base == pytest.approx(c_star, abs=1e-10)


def test_matched_funding_has_zero_pv_gain_at_pv_neutral_rate(curve):
    from alm_ftp.ftp import loan_pv

    c = pv_neutral_rate("annuity", 7.0, curve)
    assert loan_pv("annuity", 100.0, c, 7.0, curve) == pytest.approx(100.0, abs=1e-9)


@pytest.mark.parametrize("method", ["forward", "cashflow_zero"])
def test_amortizing_ftp_below_bullet_on_upward_curve(curve, tlp_fn, method):
    bullet = ftp_fixed_loan("b", "bullet", 7.0, 0.089, curve, tlp_fn, method=method)
    amort = ftp_fixed_loan("a", "annuity", 7.0, 0.089, curve, tlp_fn, method=method)
    assert curve.zero(7.0) > curve.zero(1.0)  # upward sloping
    assert amort.ftp_rate < bullet.ftp_rate


def test_ftp_flat_curve_flat_tlp_both_methods(flat):
    tlp = make_tlp_fn(0.002, 0.0)
    expected = 12 * (np.exp(0.05 / 12) - 1) + 0.002
    for method, tol in (("forward", 1e-10), ("cashflow_zero", 1e-10)):
        r = ftp_fixed_loan("x", "annuity", 5.0, 0.09, flat, tlp, method=method)
        assert r.ftp_rate == pytest.approx(expected, abs=tol)


def test_floating_loan_base_follows_repricing_tenor(curve, tlp_fn):
    r = ftp_floating_loan("f", 5.0, 0.25, 0.089, curve, tlp_fn)
    assert r.base_rate == pytest.approx(float(curve.zero_nominal(0.25, 12)))
    assert r.tlp_dec == pytest.approx(float(tlp_fn(5.0)))
    wrong = ftp_floating_loan_wrong_base(5.0, curve, tlp_fn)
    assert wrong - r.ftp_rate > 0.005  # more than 50 bps overstated on this curve


def test_floating_loan_liquidity_follows_maturity(curve, tlp_fn):
    short = ftp_floating_loan("s", 2.0, 0.25, 0.089, curve, tlp_fn)
    long = ftp_floating_loan("l", 10.0, 0.25, 0.089, curve, tlp_fn)
    assert short.base_rate == pytest.approx(long.base_rate)
    assert long.tlp_dec > short.tlp_dec


def test_term_deposit_credit_golden(flat):
    tlp = make_tlp_fn(0.001, 0.0)
    r = ftp_term_deposit("td", 0.5, 0.045, flat, tlp)
    simple = (np.exp(0.05 * 0.5) - 1) / 0.5
    assert r.base_rate == pytest.approx(simple)
    assert r.ftp_rate == pytest.approx(simple + 0.001)
    assert r.margin_dec == pytest.approx(simple + 0.001 - 0.045)


def test_casa_core_share_limits(curve, tlp_fn):
    none = ftp_casa("c", 0.02, curve, tlp_fn, 0.055, core_share=0.0)
    full = ftp_casa("c", 0.02, curve, tlp_fn, 0.055, core_share=1.0)
    assert none.ftp_rate == pytest.approx(0.055) and none.tlp_dec == 0.0
    assert full.base_rate == pytest.approx(float(curve.zero_nominal(2.0, 12)))
    assert full.ftp_rate > none.ftp_rate


def test_margin_sign_conventions():
    asset = FTPResult("a", 1, "bullet", 0.07, 0.005, 0.0, 0.075, 0.09, "asset")
    liab = FTPResult("l", 1, "bullet", 0.07, 0.005, 0.0, 0.075, 0.05, "liability")
    assert asset.margin_dec == pytest.approx(0.015)
    assert liab.margin_dec == pytest.approx(0.025)


def test_macaulay_duration_single_cash_flow(curve):
    t = np.array([3.0])
    assert macaulay_duration(np.array([100.0]), t, curve) == pytest.approx(3.0)


def test_floating_wrong_base_param_is_exposed():
    assert params.FLOATING_LOAN_REPRICING_YEARS < params.FLOATING_LOAN_TENOR_YEARS
