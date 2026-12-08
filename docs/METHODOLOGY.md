# Methodology

Cutoff 2026-11-30. Amounts in IDR bn. Rates are decimals in code. Time is in years, ACT/365 for IDR instruments (ARCHITECTURE.md section 2). USD money-market conventions (ACT/360) are not used in this project.

## 1. Curve construction (`curves.py`)

**Inputs.** Money-market nodes at 3M and 6M (SRBI, simple interest) and 13 IGSYC par yields at 1-10Y, 15Y, 20Y, 30Y (semi-annual coupons). Sources: SOURCES.md S01, S05, S06.

**Money market:** $DF(t) = 1/(1 + r t)$.

**Bootstrap.** Par yields are linearly interpolated onto the grid $t_k = k/2$. With $c_k = y_k/2$:
$$DF_k = \frac{1 - c_k \sum_{j<k} DF_j}{1 + c_k}, \quad k \ge 2, \qquad DF_1 = \frac{1}{1 + r_{6M}/2}.$$
Zero rate (continuous): $z(t) = -\ln DF(t) / t$. Forward rate between nodes: $f = \ln(DF_i/DF_{i+1})/\Delta t$.

**Repricing test.** A bond paying the par yield as coupon on the semi-annual grid prices at 100 within 0.1 bp of price (actual error is at floating-point level).

**Checks.** $DF \in (0, 1]$, strictly decreasing, forwards positive.

**Spline.** Cubic spline through node zero rates, natural (default) or clamped (zero slope at ends); flat extrapolation outside the nodes.

**NSS.**
$$z(t)=\beta_0+\beta_1\tfrac{1-e^{-t/\tau_1}}{t/\tau_1}+\beta_2\Big(\tfrac{1-e^{-t/\tau_1}}{t/\tau_1}-e^{-t/\tau_1}\Big)+\beta_3\Big(\tfrac{1-e^{-t/\tau_2}}{t/\tau_2}-e^{-t/\tau_2}\Big)$$
Fit by `scipy.optimize.least_squares` with bounds and 60 starts (seed 20261130) on the dense bootstrap zero curve. Bounds: see `params.py` and DECISIONS D-05.

**FR bond check.** Four FR bonds are priced off the curve with ACT/365 year fractions to each coupon date; the implied yield uses $(1 + y/2)^{-2t}$. Differences to quoted yields are reported.

## 2. Term liquidity premium (`tlp.py`)

$\text{TLP}(t) = a + b\ln(1+t)$, fitted by OLS on $x = \ln(1+t)$ to funding-spread points. The points are the PHEI AAA fair-yield spreads over IGS at 1, 3, 5, 7 and 10 years on 30 Nov 2026 (SOURCES S14, DATA_GAPS GAP-03); below 1Y the fitted curve is extrapolated. TLP is floored at zero. Funding curve = zero curve + TLP.

## 3. FTP (`ftp.py`)

FTP = base rate + TLP (+ other adjustments, zero here). Margin = customer rate - FTP for assets; FTP credit - customer rate for liabilities.

**Fixed loans (bullet or annuity, monthly).** The headline FTP is the strip (PV-neutral) rate, computed as balance-weighted forward rates (DECISIONS D-01, approved):
$$\text{base} = \frac{\sum_i B_i DF_i f_i}{\sum_i B_i DF_i}, \quad f_i = 12\Big(\frac{DF_{i-1}}{DF_i} - 1\Big),$$
$B_i$ = balance outstanding in period $i$. TLP is weighted with the same weights at $t_i$. This equals the PV-neutral rate: the loan rate $c$ with $PV(\text{loan at } c) = \text{principal}$ (tested). Comparison methods, shown for comparison only: (i) the cash-flow-weighted zero formula $\sum CF_i DF_i r(t_i)/\sum CF_i DF_i$ with zero rates as monthly nominal, which understates the strip rate by 16 bp (7Y bullet) to 24 bp (7Y annuity) on this curve because par rates exceed zero rates on an upward curve; (ii) par rate at Macaulay duration $D = \sum t_i CF_i DF_i / \sum CF_i DF_i$.

**Floating loan.** base = monthly-nominal zero rate at the repricing tenor; TLP = TLP(maturity). A counter-example with the base taken at maturity is reported.

**Term deposit.** Credit = simple-interest zero rate at the deposit tenor + TLP(tenor).

**CASA.** Credit = $s\,[\text{base}(T_c) + \text{TLP}(T_c)] + (1-s)\,\text{IndONIA}$ with core share $s = 0.6$ and behavioural tenor $T_c = 2$Y (assumptions).

## 4. Case study (`scenarios.py`)

Loan: IDR 2,500 bn, 7Y, monthly annuity, fixed customer rate. BI-Rate shock $\Delta$ passes through to node zero rates as $\Delta \cdot pt(t)$, $pt(t) = 1$ for $t \le 1$, $e^{-(t-1)/5}$ otherwise (assumption). Year-1 amounts are annualised on initial principal $P$:

| quantity | matched FTP | pooled FTP |
|---|---|---|
| FTP | locked at origination: FTP$_0$ | $\text{pool}_0 + \beta\Delta$, $\beta = 0.5$ |
| Corporate Banking | $(c - \text{FTP}) P$ | $(c - \text{FTP}) P$ |
| Treasury | $(\text{FTP} - F_1) P$ | $(\text{FTP} - F_1) P$ |
| Bank total | $(c - F_1) P$ | $(c - F_1) P$ |

$F_1$ = Treasury funding cost on the shocked curve: 6M zero (monthly nominal) + TLP(6M). The bank total is independent of the FTP regime (tested).

Hedge carry: $(\text{par rate at duration} - \text{6M semi-annual zero}) \times P$.

## 5. Parameters

No regulatory parameters apply to this project (FTP is an internal policy; there is no OJK or BCBS-prescribed FTP formula). Conventions and assumptions are in `src/alm_ftp/params.py`.

| parameter | value | status |
|---|---|---|
| Day count (IDR) | ACT/365 | convention (ARCHITECTURE.md section 2) |
| SBN coupon frequency | 2 | market convention for FR series |
| CASA core share / tenor | 0.60 / 2Y | assumption |
| Pass-through flat / decay | 1Y / 5Y | assumption |
| Pool beta | 0.5 | assumption |
| Treasury funding tenor | 6M | assumption |
| NSS starts / seed | 60 / 20261130 | numerical |
