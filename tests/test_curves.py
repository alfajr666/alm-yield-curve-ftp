from datetime import date

import numpy as np
import pytest

from alm_ftp import params
from alm_ftp.curves import (
    ZeroCurve,
    bond_cash_schedule,
    bootstrap_par_curve,
    cc_to_compounding,
    check_discount_factors,
    compounding_to_cc,
    fit_nss,
    nss_params_sane,
    nss_zero,
    reprice_par_bond,
    spline_curve,
)


def test_compounding_roundtrip():
    r = np.array([0.01, 0.0775, 0.12])
    assert np.allclose(cc_to_compounding(compounding_to_cc(r, 2), 2), r)
    assert np.allclose(cc_to_compounding(compounding_to_cc(r, 12), 12), r)


def test_bootstrap_golden_two_node_hand_computed():
    # 6M simple 4%: DF(0.5) = 1/1.02. 1Y par 5% semi-annual: c = 0.025.
    # DF(1) = (1 - 0.025 * DF(0.5)) / 1.025 = 0.9516986...
    boot = bootstrap_par_curve([0.5], [0.04], [1.0], [0.05])
    df_half = 1.0 / 1.02
    df_one = (1.0 - 0.025 * df_half) / 1.025
    assert boot["df"][0] == pytest.approx(df_half, abs=1e-15)
    assert boot["df"][1] == pytest.approx(df_one, abs=1e-15)
    assert df_one == pytest.approx(0.95169, abs=1e-5)


def test_flat_par_curve_gives_flat_zero_rate():
    # a flat 5% par curve is only flat in zero terms when the 6M node is a semi-annual rate
    boot = bootstrap_par_curve(
        [0.5], [(1.0 / (1.0 / 1.025) - 1.0) * 2.0], [1.0, 10.0], [0.05, 0.05]
    )
    assert np.allclose(boot["zero_cc"], 2.0 * np.log(1.025), atol=1e-12)


def test_bootstrap_reprices_input_par_bonds_below_0p1bp(inputs, res):
    ig = inputs["igsyc"]
    boot = res["cv"]["boot"]
    for t, y in zip(ig["tenor_years"], ig["par_yield_dec"]):
        price = reprice_par_bond(y, t, boot)
        assert abs(price - 100.0) / 100.0 * 1e4 < 0.1  # basis points of price
    assert res["cv"]["max_reprice_error_bp"] < 1e-6


def test_discount_factors_monotone_in_unit_interval(res):
    chk = res["cv"]["df_checks"]
    assert chk["in_unit_interval"] and chk["strictly_decreasing"] and chk["positive_forwards"]


def test_check_discount_factors_flags_bad_curve():
    t = np.array([1.0, 2.0, 3.0])
    assert not check_discount_factors(t, np.array([0.95, 0.96, 0.90]))["strictly_decreasing"]
    assert not check_discount_factors(t, np.array([1.05, 0.96, 0.90]))["in_unit_interval"]


def test_bootstrap_requires_six_month_node():
    with pytest.raises(ValueError):
        bootstrap_par_curve([0.25], [0.06], [1.0, 2.0], [0.065, 0.07])


def test_spline_passes_through_nodes_natural_and_clamped(res):
    cv = res["cv"]
    for bc in ("natural", "clamped"):
        c = spline_curve(cv["node_t"], cv["node_z"], bc)
        assert np.allclose(c.zero(cv["node_t"]), cv["node_z"], atol=1e-12)


def test_clamped_spline_has_zero_slope_at_ends(res):
    cv = res["cv"]
    c = spline_curve(cv["node_t"], cv["node_z"], "clamped")
    h = 1e-5
    slope0 = (c.zero(cv["node_t"][0] + h) - c.zero(cv["node_t"][0])) / h
    assert abs(float(slope0)) < 1e-3


def test_spline_interpolation_close_to_dense_bootstrap(res):
    assert res["cv"]["spline_rmse_bps"] < 1.0


def test_nss_limits():
    p = (0.075, -0.01, 0.02, -0.01, 1.5, 6.0)
    assert float(nss_zero(1e-6, p)) == pytest.approx(0.075 - 0.01, abs=1e-6)
    assert float(nss_zero(1e4, p)) == pytest.approx(0.075, abs=1e-4)


def test_nss_fit_recovers_known_curve():
    true = (0.07, -0.015, 0.01, 0.01, 1.5, 7.0)
    t = np.linspace(0.25, 30, 60)
    p, rmse = fit_nss(t, nss_zero(t, true), n_starts=20)
    assert rmse < 0.5
    assert np.max(np.abs(nss_zero(t, p) - nss_zero(t, true))) < 2e-4


def test_nss_fit_on_real_curve_is_tight_and_sane(res):
    cv = res["cv"]
    assert cv["nss_rmse_bps"] < 3.0
    assert all(nss_params_sane(cv["nss_params"]).values())


def test_nss_fit_is_deterministic(res):
    cv = res["cv"]
    p2, _ = fit_nss(cv["boot"]["t_years"], cv["boot"]["zero_cc"])
    assert np.allclose(p2, cv["nss_params"])


def test_curve_par_rate_consistent_with_input(res, inputs):
    c = res["curve"]
    ig = inputs["igsyc"].set_index("tenor_years")["par_yield_dec"]
    for t in (2.0, 5.0, 10.0):
        assert abs(c.par_rate(t) - ig[t]) * 1e4 < 1.0


def test_fr_benchmark_bonds_within_10bp_of_curve(res):
    assert len(res["fr_check"]) == 4
    assert max(abs(r["diff_bps"]) for r in res["fr_check"]) < 10.0


def test_bond_cash_schedule_golden():
    times, accrued = bond_cash_schedule(date(2026, 11, 30), date(2031, 3, 15), 0.05875)
    assert len(times) == 9  # 2027-03-15 ... 2031-03-15
    assert times[0] == pytest.approx(105 / 365)
    # previous coupon 2026-09-15, 76 days elapsed of a 181-day period
    assert accrued == pytest.approx(100 * 0.05875 / 2 * 76 / 181)


def test_zero_curve_df_matches_zero_rate():
    c = ZeroCurve(np.array([1.0, 2.0]), np.array([0.05, 0.05]))
    assert float(c.df(1.5)) == pytest.approx(np.exp(-0.05 * 1.5))
    assert params.COUPONS_PER_YEAR == 2
