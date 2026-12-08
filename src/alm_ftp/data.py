"""Loading, conversion (raw to processed) and validation of input data. All file I/O lives here."""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from typing import Dict

import pandas as pd

from .schemas import (
    BankMetricRow,
    FRBondRow,
    FundingSpreadRow,
    IGSYCTable,
    MoneyMarketRow,
    PolicyRow,
)

REPO_RAW_URL = (
    "https://raw.githubusercontent.com/alfajr666/alm-yield-curve-ftp/main/data/processed/"
)
PROCESSED_FILES = {
    "igsyc": "igsyc_20261130.csv",
    "money_market": "money_market_20261130.csv",
    "fr_bonds": "fr_benchmark_bonds_20261130.csv",
    "policy": "policy_and_fx.csv",
    "bank_metrics": "bank_metrics_q3_2026.csv",
    "funding_spreads": "funding_spreads_aaa_20261130.csv",
}


def default_root() -> Path:
    """Repository root (two levels above this file's package directory)."""
    return Path(__file__).resolve().parents[2]


def build_processed(raw_dir: Path, processed_dir: Path) -> None:
    """Convert raw transcriptions (percent) to processed files (decimals)."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    ig = pd.read_csv(raw_dir / "igsyc_20261130.csv")
    ig = ig.assign(par_yield_dec=ig["yield_pct"] / 100.0)
    ig[["tenor_years", "benchmark_series", "par_yield_dec", "as_of", "source_id"]].to_csv(
        processed_dir / PROCESSED_FILES["igsyc"], index=False
    )
    mm = pd.read_csv(raw_dir / "money_market_20261130.csv")
    mm = mm.assign(rate_dec=mm["rate_pct"] / 100.0).drop(columns="rate_pct")
    mm.to_csv(processed_dir / PROCESSED_FILES["money_market"], index=False)
    fr = pd.read_csv(raw_dir / "fr_benchmark_bonds_20261130.csv")
    fr = fr.assign(coupon_dec=fr["coupon_pct"] / 100.0, yield_dec=fr["yield_pct"] / 100.0)
    fr = fr.drop(columns=["coupon_pct", "yield_pct"])
    fr.to_csv(processed_dir / PROCESSED_FILES["fr_bonds"], index=False)
    pol = pd.read_csv(raw_dir / "policy_and_fx.csv")
    is_pct = pol["unit"] == "pct"
    pol.loc[is_pct, "value"] = pol.loc[is_pct, "value"] / 100.0
    pol.loc[is_pct, "unit"] = "dec"
    pol.to_csv(processed_dir / PROCESSED_FILES["policy"], index=False)
    bm = pd.read_csv(raw_dir / "bank_metrics_q3_2026.csv")
    is_pct = bm["unit"] == "pct"
    bm.loc[is_pct, "value"] = bm.loc[is_pct, "value"] / 100.0
    bm.loc[is_pct, "unit"] = "dec"
    bm.to_csv(processed_dir / PROCESSED_FILES["bank_metrics"], index=False)
    # Bank term-funding spread proxy: PHEI AAA fair yield minus IGS, as printed (bp).
    rt = pd.read_csv(raw_dir / "phei_rating_fair_yields_20261130.csv")
    fs = rt.assign(funding_spread_bps=rt["aaa_spread_bps"], rating="AAA")
    fs[["tenor_years", "funding_spread_bps", "rating", "as_of", "source_id"]].to_csv(
        processed_dir / PROCESSED_FILES["funding_spreads"], index=False
    )


def _read(processed_dir: str | Path, key: str, **kw) -> pd.DataFrame:
    name = PROCESSED_FILES[key]
    local = Path(processed_dir) / name
    if local.exists():
        return pd.read_csv(local, **kw)
    with urllib.request.urlopen(REPO_RAW_URL + name, timeout=30) as resp:  # pragma: no cover
        return pd.read_csv(resp, **kw)


def load_inputs(processed_dir: str | Path | None = None) -> Dict[str, pd.DataFrame]:
    """Load and validate all processed inputs. Raises pydantic.ValidationError on bad data."""
    pdir = Path(processed_dir) if processed_dir else default_root() / "data" / "processed"
    out = {
        "igsyc": _read(pdir, "igsyc"),
        "money_market": _read(pdir, "money_market"),
        "fr_bonds": _read(pdir, "fr_bonds"),
        "policy": _read(pdir, "policy"),
        "bank_metrics": _read(pdir, "bank_metrics"),
        "funding_spreads": _read(pdir, "funding_spreads"),
    }
    IGSYCTable(rows=out["igsyc"].to_dict("records"))
    for key, model in (
        ("money_market", MoneyMarketRow),
        ("fr_bonds", FRBondRow),
        ("policy", PolicyRow),
        ("bank_metrics", BankMetricRow),
        ("funding_spreads", FundingSpreadRow),
    ):
        for rec in out[key].fillna("").to_dict("records"):
            model(**rec)
    return out


def policy_value(policy: pd.DataFrame, item: str):
    """Return (value, as_of) for a policy/FX item."""
    row = policy.loc[policy["item"] == item].iloc[0]
    return float(row["value"]), str(row["as_of"])


def bank_metric(bank: pd.DataFrame, entity: str, metric: str, period: str | None = None) -> float:
    """Return a bank metric value (decimal for rates)."""
    m = (bank["entity"] == entity) & (bank["metric"] == metric)
    if period is not None:
        m &= bank["period"].str.startswith(period)
    return float(bank.loc[m].iloc[0]["value"])


def write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def in_colab() -> bool:
    return "google.colab" in sys.modules
