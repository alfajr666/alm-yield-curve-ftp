"""Pydantic v2 models validating the processed inputs (rates as decimals)."""

from __future__ import annotations

from datetime import date
from typing import List

from pydantic import BaseModel, Field, field_validator, model_validator


class IGSYCRow(BaseModel):
    tenor_years: float = Field(gt=0)
    benchmark_series: str
    par_yield_dec: float = Field(gt=0, lt=0.5)
    as_of: date
    source_id: str


class MoneyMarketRow(BaseModel):
    instrument: str
    tenor_years: float = Field(gt=0, lt=1.0)
    rate_dec: float = Field(gt=0, lt=0.5)
    as_of: date
    source_id: str
    note: str = ""


class FRBondRow(BaseModel):
    series: str
    coupon_dec: float = Field(gt=0, lt=0.5)
    maturity_date: date
    yield_dec: float = Field(gt=0, lt=0.5)
    as_of: date
    source_id: str

    @model_validator(mode="after")
    def maturity_after_as_of(self):
        if self.maturity_date <= self.as_of:
            raise ValueError("maturity must be after as_of")
        return self


class PolicyRow(BaseModel):
    item: str
    value: float
    unit: str
    as_of: date
    source_id: str
    note: str = ""


class BankMetricRow(BaseModel):
    entity: str
    metric: str
    value: float
    unit: str
    period: str
    basis: str
    source_id: str

    @field_validator("source_id")
    @classmethod
    def source_id_format(cls, v: str) -> str:
        if not v.startswith("S"):
            raise ValueError("source_id must reference a SOURCES.md row (S..)")
        return v


class FundingSpreadRow(BaseModel):
    tenor_years: float = Field(gt=0)
    funding_spread_bps: float = Field(ge=0, lt=1000)


class IGSYCTable(BaseModel):
    rows: List[IGSYCRow]

    @model_validator(mode="after")
    def increasing_tenors(self):
        t = [r.tenor_years for r in self.rows]
        if any(b <= a for a, b in zip(t, t[1:])):
            raise ValueError("tenors must be strictly increasing")
        return self
