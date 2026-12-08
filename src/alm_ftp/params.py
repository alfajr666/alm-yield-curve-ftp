"""Conventions and assumptions. Every non-market parameter lives here with its status.

Market data is NOT stored here (see data/raw/SOURCES.md). The values below are either
conventions or stated assumptions (SOURCES.md row S15, docs/DECISIONS.md).
"""

AS_OF = "2026-11-30"
DATA_SEED = 20261130  # numpy.random.default_rng seed for any randomised optimiser starts

# Day count: ACT/365 for IDR instruments (ARCHITECTURE.md section 2).
IDR_DAY_COUNT_BASIS = 365
COUPONS_PER_YEAR = 2  # semi-annual SBN coupons (convention for FR series)

# Nelson-Siegel-Svensson fit settings (zero rates in decimals, t in years).
# Optimiser variables: beta0, beta1, beta2, beta3, tau1, ratio with tau2 = ratio * tau1.
# Forcing tau2 >= 1.5 * tau1 avoids the near-degenerate fit where tau1 ~ tau2 and beta2, beta3
# become large with opposite signs. A small ridge penalty (NSS_RIDGE, on beta2 and beta3) keeps
# the humps moderate when the curve is almost flat beyond 10Y.
NSS_LOWER = (0.0, -0.15, -0.15, -0.15, 0.2, 1.5)
NSS_UPPER = (0.20, 0.15, 0.15, 0.15, 5.0, 12.0)
NSS_RIDGE = 0.002
NSS_N_STARTS = 60

# Behavioural assumptions (ASSUMPTION: no bank disclosure of these was retrieved).
CASA_CORE_SHARE = 0.60  # share of CASA balances treated as core (stable)
CASA_CORE_TENOR_YEARS = 2.0  # behavioural tenor credited to the core share
CASA_NONCORE_TENOR_YEARS = 1.0 / 365.0  # overnight, base rate = IndONIA

# BI-Rate pass-through to the SBN curve (ASSUMPTION): full pass-through up to
# PASS_THROUGH_FLAT_YEARS, then exponential decay with scale PASS_THROUGH_DECAY_YEARS.
PASS_THROUGH_FLAT_YEARS = 1.0
PASS_THROUGH_DECAY_YEARS = 5.0

# Share of a BI-Rate move passed to the bank-wide average cost of funds, which drives a
# pooled-rate FTP (ASSUMPTION; CASA-heavy funding makes the pooled rate sticky).
POOL_BETA = 0.5

# Scenario grid for the BI-Rate move, in basis points.
BI_SHOCKS_BPS = (-50, -25, 0, 25, 50)

# Case study (BRIEFS.md P1 item 4).
CASE_PRINCIPAL_IDR_BN = 2500.0
CASE_TENOR_YEARS = 7.0
CASE_PAYMENTS_PER_YEAR = 12
# Treasury's marginal wholesale funding tenor for the unhedged carry calculation (ASSUMPTION).
TREASURY_FUNDING_TENOR_YEARS = 0.5

# Examples
FLOATING_LOAN_TENOR_YEARS = 5.0
FLOATING_LOAN_REPRICING_YEARS = 0.25
TERM_DEPOSIT_TENOR_YEARS = 0.5
BULLET_LOAN_TENOR_YEARS = 7.0
