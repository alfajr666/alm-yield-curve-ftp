import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from alm_ftp import params
from alm_ftp.data import build_processed, load_inputs
from alm_ftp.schemas import FRBondRow, IGSYCTable
from alm_ftp.scenarios import pass_through, shock_curve

ROOT = Path(__file__).resolve().parents[1]


def test_pass_through_shape():
    t = np.array([0.25, 1.0, 2.0, 7.0, 30.0])
    pt = pass_through(t)
    assert pt[0] == 1.0 and pt[1] == 1.0
    assert np.all(np.diff(pt) < 0) or np.all(np.diff(pt) <= 0)
    assert np.all((pt > 0) & (pt <= 1))
    assert pt[3] == pytest.approx(np.exp(-6.0 / params.PASS_THROUGH_DECAY_YEARS))


def test_shock_curve_moves_short_end_fully(curve):
    shocked = shock_curve(curve, 0.0025)
    assert float(shocked.zero(0.5) - curve.zero(0.5)) == pytest.approx(0.0025, abs=1e-12)
    assert float(shocked.zero(10.0) - curve.zero(10.0)) < 0.0025


def test_case_bank_total_equals_sum_of_units_both_methods(res):
    for row in res["case"]["rows"]:
        for m in ("matched", "pooled"):
            total = row[m]["corp_banking_margin_bn"] + row[m]["treasury_pnl_bn"]
            assert total == pytest.approx(row["bank_total_bn"], abs=1e-9)


def test_case_matched_corp_banking_margin_locked_and_pooled_moves(res):
    rows = res["case"]["rows"]
    m = {r["matched"]["corp_banking_margin_bn"] for r in rows}
    assert len(m) == 1
    base = next(r for r in rows if r["shock_bps"] == 0)
    up = next(r for r in rows if r["shock_bps"] == 50)
    d = up["pooled"]["corp_banking_margin_bn"] - base["pooled"]["corp_banking_margin_bn"]
    assert d == pytest.approx(-params.POOL_BETA * 0.005 * params.CASE_PRINCIPAL_IDR_BN)


def test_case_treasury_bears_full_short_rate_move_under_matched(res):
    rows = {r["shock_bps"]: r for r in res["case"]["rows"]}
    d_tr = rows[50]["matched"]["treasury_pnl_bn"] - rows[0]["matched"]["treasury_pnl_bn"]
    d_funding = rows[50]["funding_cost_dec"] - rows[0]["funding_cost_dec"]
    assert d_tr == pytest.approx(-d_funding * params.CASE_PRINCIPAL_IDR_BN)
    # the 6M zero moves fully; the 0.3 bp excess is the cc to monthly-nominal conversion
    assert d_funding == pytest.approx(0.005, abs=5e-5)


def test_case_origination_margin_inflated_under_pooled_ftp(res):
    om = res["case"]["origination_margin_bn"]
    assert om["pooled_corp_banking"] > om["matched_corp_banking"]
    assert om["pooled_treasury"] < 0 < om["matched_treasury"]


def test_case_new_loan_ftp_rises_with_bi_rate(res):
    rows = sorted(res["case"]["rows"], key=lambda r: r["shock_bps"])
    v = [r["matched"]["new_loan_ftp_dec"] for r in rows]
    assert all(b > a for a, b in zip(v, v[1:]))


def test_hedge_carry_positive_on_upward_curve(res):
    assert res["case"]["hedge"]["annual_carry_cost_idr_bn"] > 0


def test_processed_inputs_validate(inputs):
    assert len(inputs["igsyc"]) == 13 and len(inputs["money_market"]) == 2


def test_schema_rejects_bad_tenor_order_and_bad_yield():
    row = dict(benchmark_series="FR", par_yield_dec=0.07, as_of="2026-11-30", source_id="S01")
    with pytest.raises(ValidationError):
        IGSYCTable(rows=[dict(tenor_years=2, **row), dict(tenor_years=1, **row)])
    with pytest.raises(ValidationError):
        IGSYCTable(rows=[dict(tenor_years=1, **{**row, "par_yield_dec": 7.0})])


def test_schema_rejects_bond_maturing_before_as_of():
    with pytest.raises(ValidationError):
        FRBondRow(
            series="X",
            coupon_dec=0.06,
            maturity_date="2026-01-01",
            yield_dec=0.07,
            as_of="2026-11-30",
            source_id="S03",
        )


def test_processed_files_are_exact_conversion_of_raw(tmp_path):
    build_processed(ROOT / "data" / "raw", tmp_path)
    raw = pd.read_csv(ROOT / "data" / "raw" / "igsyc_20261130.csv")
    new = pd.read_csv(tmp_path / "igsyc_20261130.csv")
    assert np.allclose(new["par_yield_dec"], raw["yield_pct"] / 100.0)
    committed = pd.read_csv(ROOT / "data" / "processed" / "igsyc_20261130.csv")
    assert np.allclose(committed["par_yield_dec"], new["par_yield_dec"])
    load_inputs(ROOT / "data" / "processed")


def test_every_source_id_in_data_has_a_sources_row():
    sources = (ROOT / "data" / "raw" / "SOURCES.md").read_text(encoding="utf-8")
    ids_defined = set(re.findall(r"^\| (S\d+) \|", sources, flags=re.M))
    used = set()
    for f in (ROOT / "data" / "processed").glob("*.csv"):
        df = pd.read_csv(f, comment="#")
        if "source_id" in df.columns:
            used |= set(df["source_id"])
    assert used and used <= ids_defined


def test_funding_spreads_are_sourced_aaa_spreads():
    raw = pd.read_csv(ROOT / "data" / "raw" / "phei_rating_fair_yields_20261130.csv")
    fs = pd.read_csv(ROOT / "data" / "processed" / "funding_spreads_aaa_20261130.csv")
    assert list(fs["funding_spread_bps"]) == list(raw["aaa_spread_bps"])
    assert set(fs["source_id"]) == {"S14"}
    # printed spreads agree with printed yields to within 1 bp of rounding
    diff = (raw["aaa_pct"] - raw["igs_pct"]) * 100 - raw["aaa_spread_bps"]
    assert diff.abs().max() <= 1.0 + 1e-9
    assert not list((ROOT / "data" / "processed").glob("illustrative*"))


def test_summary_contract(summary):
    for k in (
        "project",
        "as_of",
        "generated_at",
        "units",
        "data_gaps",
        "curve",
        "nss_params",
        "fit_rmse_bps",
        "tlp_curve",
        "ftp_examples",
        "bi_rate",
        "indonia",
    ):
        assert k in summary
    assert summary["project"] == "alm-yield-curve-ftp" and summary["as_of"] == "2026-11-30"
    assert summary["units"] == {"idr": "IDR bn", "usd": "USD mn", "rates": "decimal"}
    c = summary["curve"]
    n = len(c["tenors_years"])
    assert n == len(c["par_yields"]) == len(c["zero_rates"]) == len(c["discount_factors"])
    assert c["method"] in ("nss", "cubic_spline")
    assert len(summary["tlp_curve"]["tenors_years"]) == len(summary["tlp_curve"]["tlp_bps"])
    need = {
        "name",
        "tenor_years",
        "amortization",
        "ftp_rate",
        "base_rate",
        "tlp_bps",
        "customer_rate",
        "nim_contribution_bps",
    }
    assert all(need <= set(e) for e in summary["ftp_examples"])
    assert summary["bi_rate"]["value"] == 0.06 and summary["indonia"]["as_of"] == "2026-12-04"


def test_committed_summary_is_valid_json_and_finite():
    d = json.loads((ROOT / "outputs" / "summary.json").read_text())

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, float):
            assert np.isfinite(o)

    walk(d)
    assert d["project"] == "alm-yield-curve-ftp"
