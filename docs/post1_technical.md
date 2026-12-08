---
title: "Building an SBN Zero Curve and a Matched-Maturity FTP Engine in Python"
description: "Bootstrapping the 30 November 2026 Indonesian government bond curve, adding a term liquidity premium, and pricing loans and deposits with funds transfer pricing."
pubDate: 2026-12-10
author: "Fajaranz"
tags: ["alm", "treasury", "ftp", "yield-curve", "python", "indonesia"]
image:
  url: "/api/images/alm-yield-curve-ftp.png"
  alt: "Par, zero and forward curves for Indonesian government bonds on 30 November 2026"
---

Funds transfer pricing (FTP) is the internal price a bank's treasury charges business units for the funds they lend and pays them for the funds they raise. Its quality depends on two things: the curve it is built from, and the rule that maps a product's cash flows to that curve. This post builds both for Indonesian rupiah (IDR) products as of 30 November 2026, using sourced market data and an open Python package, `alm_ftp`.

The repository is at [github.com/alfajr666/alm-yield-curve-ftp](https://github.com/alfajr666/alm-yield-curve-ftp). The executed notebook can be opened in [Colab](https://colab.research.google.com/github/alfajr666/alm-yield-curve-ftp/blob/main/notebooks/yield_curve_and_ftp.ipynb). Every figure quoted below is produced by the engine and stored in `outputs/summary.json`, or comes from the provenance table in `data/raw/SOURCES.md`.

Every market input is sourced. The one proxy worth flagging is the bank term-funding curve: no Indonesian bank publishes its funding cost by tenor, so the liquidity premium is calibrated to PHEI's fair-yield spread of AAA-rated bonds over the government curve on the same date. The large Indonesian banks are rated idAAA, so this is the market's price for AAA term funding, though it is a curve for all AAA issuers, not for banks alone.

## What the engine does

The pipeline has four steps. First, bootstrap a zero curve from par yields so that every input bond reprices to par. Second, represent that curve two ways, as a cubic spline and as a Nelson-Siegel-Svensson (NSS) fit, and report how well each reproduces the bootstrap. Third, add a term liquidity premium (TLP) to turn the risk-free curve into a bank funding curve. Fourth, price loans and deposits by matching each product's cash flows to the curve.

## Data

The curve inputs are the 13 tenors of the Indonesia Government Securities Yield Curve (IGSYC) published by PHEI, from 1 to 30 years, as of the close on 30 November 2026. I could not reach the PHEI site from the build environment, so the values were taken from a table in the BCA Sekuritas FI Daily Notes of 1 December 2026, which reproduces the IGSYC. That makes the source secondary, and `SOURCES.md` says so. For example, the 1-year yield is 6.796%, the 5-year is 7.618% and the 10-year is 7.754%.

The IGSYC starts at one year. For the short end I used Bank Indonesia (BI) data on Bank Indonesia Rupiah Securities (SRBI): a 3-month secondary-market yield of 6.48% on 30 November 2026, and the 6-month auction yield of 6.678% from the auction of 20 November 2026, the latest one I could retrieve on or before the cutoff. A 1-month node could not be retrieved and is not used. The 3-month label was ambiguous in the retrieved text, which is recorded as a data gap.

As a check on the curve I also took four actual FR benchmark bonds, with coupon, maturity date and yield: FR0109, FR0108, FR0106 and FR0107. Policy context comes from BI: the BI-Rate stands at 6.00% after a 25 bp increase decided on 17 to 18 November 2026, and IndONIA, the overnight rate, was 5.528% on 4 December 2026. This is a post-cutoff (4 Dec 2026) fixing: I found no fixing on or before 30 November, so I used the nearest available one and recorded the date. It is used only for the overnight part of the CASA credit. The JISDOR reference rate on 30 November was IDR 18,392 per US dollar.

For customer-rate calibration I used the industry weighted-average lending rate of 8.9% and the 6-month time deposit rate for August 2026 (secondary, citing BI data), and a 3Q26 cost of funds of 2.3% for a large listed bank from a broker note. These are proxies, not any bank's pricing.

## Bootstrapping the zero curve

Bonds with maturity below one year use simple interest, so the discount factor is

$$DF(t) = \frac{1}{1 + r\,t}.$$

From one year, each par yield $y_k$ defines a bond with a semi-annual coupon $c = y_k/2$ that must price at par:

$$1 = c \sum_{j<k} DF_j + (1 + c)\,DF_k \quad\Longrightarrow\quad DF_k = \frac{1 - c \sum_{j<k} DF_j}{1 + c}.$$

The IGSYC gives par yields at 1 to 10 years annually and at 15, 20 and 30 years. The engine interpolates par yields linearly onto the semi-annual coupon grid and solves the recursion forward. The 6-month money-market node supplies the first discount factor. Here is the core of `curves.bootstrap_par_curve`:

```python
for k in range(1, n):
    c = par_grid[k] / freq
    df[k] = (1.0 - c * df[:k].sum()) / (1.0 + c)
```

Zero rates are continuously compounded, $z(t) = -\ln DF(t)/t$. The 10-year zero rate is 7.661% against a 10-year par yield of 7.754%. Expressed on the same semi-annual basis the zero is about 5.6 bp above the par yield, as expected on an upward-sloping curve.

The repricing test is the one that matters. For each of the 13 input yields the engine prices a bond paying that yield as coupon, using the bootstrapped discount factors. The largest deviation from par is 2.8e-12 bp of price, which is floating-point noise. The tests require it to be below 0.1 bp. The discount factors are strictly decreasing and inside (0, 1], and forward rates are positive, between 6.71% and 8.15%.

## Two representations: cubic spline and NSS

The pricing curve is a cubic spline through the node zero rates, flat outside the node range. It reproduces the nodes exactly, so the repricing result carries over. Evaluated on the dense semi-annual grid, its root-mean-square error against the bootstrap is 0.30 bp.

The NSS curve is a six-parameter smoother:

$$z(t)=\beta_0+\beta_1\frac{1-e^{-t/\tau_1}}{t/\tau_1}+\beta_2\left(\frac{1-e^{-t/\tau_1}}{t/\tau_1}-e^{-t/\tau_1}\right)+\beta_3\left(\frac{1-e^{-t/\tau_2}}{t/\tau_2}-e^{-t/\tau_2}\right).$$

The fit uses bounded least squares from 60 random starts with a fixed seed. An unconstrained fit tends to settle on $\tau_1 \approx \tau_2$, with large offsetting values of $\beta_2$ and $\beta_3$. That reproduces the curve but is not a stable description of it. The engine therefore forces $\tau_2 \ge 1.5\,\tau_1$ and adds a small ridge penalty on $\beta_2$ and $\beta_3$. The fitted parameters are $\beta_0$ = 0.0759, $\beta_1$ = -0.0115, $\beta_2$ = -0.0326, $\beta_3$ = 0.0345, $\tau_1$ = 1.30 and $\tau_2$ = 1.95. The fit error is 1.28 bp RMSE. The long-run level $\beta_0$ of 7.59% is close to the 30-year zero rate of 7.63%.

For FTP the spline is the pricing curve. NSS is kept as a smooth cross-check and for extrapolation.

## Out-of-sample check on real FR bonds

The curve was built from IGSYC par yields, not from the FR bonds. Pricing the four benchmark bonds off the curve and converting back to yield gives differences against the quoted yields of -3.5 bp for FR0109, 0.7 bp for FR0108, 4.5 bp for FR0106 and 2.1 bp for FR0107. The tests require every difference to be below 10 bp. The residuals reflect the IGSYC being a fitted curve at fixed tenors, the ACT/365 day count used here, and bond-specific richness or cheapness. They are not evidence of a bootstrap error, which the par-repricing test rules out.

## Term liquidity premium

The funding curve is the risk-free curve plus a premium for the liquidity of the tenor:

$$\text{TLP}(t) = a + b\,\ln(1+t).$$

The logarithm makes the premium rise quickly at short tenors and flatten, which matches the intuition that the first year of tenor costs more liquidity than the twentieth. The engine calibrates $a$ and $b$ by ordinary least squares on $\ln(1+t)$.

I did not find a bank disclosure of funding cost by tenor. The industry deposit rates by tenor that I did retrieve are not monotone (the 24-month rate is lower than the 3-month rate), so they cannot define a funding curve. The calibration therefore uses the PHEI fair-yield table by rating for 30 November 2026, as reprinted in the BCA Sekuritas FI Daily Notes of 1 December 2026: the AAA spread over the government curve is 49 bp at one year, 53 bp at three, 60 bp at five, 68 bp at seven and 71 bp at ten. The fit gives $a$ = 37.2 bp and $b$ = 13.7 bp with a 2.2 bp RMSE, and a TLP of 46.8 bp at one year, 61.9 bp at five years and 70.2 bp at ten years. Two caveats. The AAA spread contains some credit premium as well as liquidity premium, so it is an upper-bound proxy for a pure TLP. And the table stops at one year, so the 3-month and 6-month premia (40 bp and 43 bp) are extrapolated from the fitted curve. The spread also moves: on 17 November the 10-year AAA spread was 53 bp.

## Matched-maturity FTP

A loan's FTP should equal the cost of a funding strip that matches its cash flows. The specification's formula weights zero rates by discounted cash flows:

$$\text{FTP} = \frac{\sum_i CF_i\,DF_i\,r(t_i)}{\sum_i CF_i\,DF_i}.$$

I implemented it, and found it understates the Treasury-neutral rate on an upward-sloping curve. A par rate exceeds the zero rate at the same maturity, and the formula averages zero rates. For the 7-year annuity the bias is 24 bp, and for the 7-year bullet 16 bp. The headline method is therefore the balance-weighted forward rate:

$$\text{FTP}_{base} = \frac{\sum_i B_i\,DF_i\,f_i}{\sum_i B_i\,DF_i},\qquad f_i = m\left(\frac{DF_{i-1}}{DF_i} - 1\right),$$

where $B_i$ is the balance outstanding in period $i$ and $m = 12$ for monthly payments. Funding each period's balance at the forward rate has the same present value as the loan's cash flows, so Treasury is neutral at origination. For a bullet loan this equals the PV-neutral (par) rate exactly. For an annuity it equals the PV-neutral rate when the schedule is run at that rate. Both identities are tested to 1e-10. The TLP uses the same weights.

```python
df = curve.df(t_years)
df_prev = np.concatenate([[1.0], df[:-1]])
fwd = freq * (df_prev / df - 1.0)
w = balance_open * df
w = w / w.sum()
base, tlp = float(np.sum(w * fwd)), float(np.sum(w * tlp_fn(t_years)))
```

A duration-based approximation, the par rate at the loan's Macaulay duration, gives 7.81% for the annuity against 7.93% from the full method. The annuity's Macaulay duration is 3.23 years against a 7-year contractual maturity.

On the 30 November curve, a 7-year amortizing loan has an FTP of 7.93% and a 7-year bullet loan of 8.16%. The amortizing loan is cheaper to fund by 22 bp because its average life is shorter and the curve slopes upward. A test asserts that ordering.

## Rate risk follows repricing, liquidity follows maturity

A floating-rate loan is the case where the rule matters most. Its interest rate risk resets with the index, so the base rate should come from the repricing tenor. Its liquidity need lasts until contractual maturity, so the TLP should come from the maturity tenor. For a 5-year loan repricing every 3 months, the engine uses the 3-month rate of 6.45% as base and a 62 bp TLP, for an FTP of 7.06%. Taking the base from the 5-year tenor would give an FTP of 8.18%, an overstatement of 111 bp that would make floating loans look unprofitable for no economic reason.

Deposits get a credit rather than a charge. A 6-month term deposit is credited the simple-interest 6-month rate plus the 6-month TLP, 7.11% in total. Against the industry 6-month deposit rate of 5.6% that leaves 151 bp for the deposit-gathering unit. Current and savings accounts (CASA) are split: a core share, assumed at 60 percent, is credited at the 2-year tenor, and the remainder at overnight IndONIA. The resulting credit is 6.70%. The CASA customer rate is a proxy, the blended cost of funds above, because no CASA-only rate was retrieved, so the margin of 440 bp should be read as an order of magnitude. The core share and tenor are assumptions in `params.py`.

| Product | Base | TLP (bp) | FTP | Customer rate | Margin (bp) |
|---|---|---|---|---|---|
| Bullet loan, 7Y | 7.60% | 55 | 8.16% | 8.90% | 74 |
| Amortizing loan, 7Y | 7.41% | 52 | 7.93% | 8.90% | 97 |
| Floating loan, 5Y, 3M reset | 6.45% | 62 | 7.06% | 8.90% | 184 |
| Term deposit, 6M | 6.68% | 43 | 7.11% | 5.60% | 151 |
| CASA (60% core) | 6.39% | 31 | 6.70% | 2.30% | 440 |

## A pooled rate misallocates risk

The repository's case is a IDR 2,500 bn 7-year amortizing loan priced at 8.9%. Under a single pooled-rate FTP set at the 2.3% cost of funds, Corporate Banking reports a margin of 660 bp. Under matched-maturity FTP the loan carries a 7.93% transfer price (7.41% base plus 52 bp TLP) and the margin is 97 bp. If the pool rate is set instead at the 6-month deposit rate of 5.6%, the pooled margin is still 330 bp.

The BI-Rate scenarios apply a parallel move to the short end, with full pass-through up to 1 year and exponential decay beyond, with a 5-year scale. This pass-through is an assumption, as is a 0.5 sensitivity of the pooled rate to the BI-Rate. For a +50 bp move, year-1 Corporate Banking margin changes by -6.25 bn under the pooled rate and 0.0 bn under matched FTP. Treasury's result changes by -6.32 bn under the pooled rate and -12.57 bn under matched FTP, unhedged. The bank-level change is -12.57 bn in both regimes: FTP moves margin between units but does not create it. A test asserts that the two units always sum to the bank total.

## Limitations

- The IGSYC is a broker reproduction, and the 3-month and 6-month nodes are SRBI yields rather than Treasury bill yields. There is no 1-month node. No IDR swap curve is used, so SBN is the risk-free proxy.
- The TLP is calibrated to a market-wide AAA spread, not to a bank's own funding curve, and is extrapolated below one year. The level of every FTP and margin in this post depends on it.
- Customer rates are industry or proxy values. The Bank Mandiri net interest margin appears at 3.9% for the 3Q26 quarter (bank-only, from a broker research note, a secondary source) and 4.43% for 9M26 year-to-date (from press coverage, also secondary). The period bases differ and were not reconciled, so neither feeds the engine.
- Behavioural parameters (CASA core share and tenor, pass-through, pooled-rate sensitivity) are assumptions.
- Year-1 case figures use the initial principal and ignore amortization during the year. Prepayment, credit spread and option costs are not modelled.
- Retrieved values were read from page text returned by a retrieval tool, and the original PDFs were not archived.

## Reproduce

```
pip install -r requirements.txt && pip install -e .
python scripts/run_pipeline.py
pytest -q
```

The repository holds 55 tests, including the par-repricing test, discount-factor monotonicity, hand-computed golden examples and schema validation of the processed data. The data gaps are listed in `docs/DATA_GAPS.md` (GAP-01; GAP-02; GAP-03; GAP-04; GAP-05; GAP-06; GAP-07) and every simplification in `docs/DECISIONS.md`.
