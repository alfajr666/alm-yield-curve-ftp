---
title: "Who Owns the Rate Risk? A Treasury Meeting About One Infrastructure Loan"
description: "A fictional ALCO discussion shows how a pooled funds transfer price hides the risk in a IDR 2,500 bn seven-year loan, and what changes with matched-maturity pricing."
pubDate: 2026-12-14
author: "Fajaranz"
tags: ["alm", "treasury", "ftp", "alco", "indonesia", "banking"]
image:
  url: "/api/images/alm-ftp-who-owns-rate-risk.png"
  alt: "Corporate Banking and Treasury margin under pooled and matched transfer pricing"
---

*Illustrative scenario. The bank and characters are fictional; balance sheet scale is calibrated to public Q3 2026 disclosures.*

Bank Nusantara Sejahtera is a fictional bank in the largest capital group, KBMI 4. Its loan book is of the order of the biggest listed banks: public Q3 2026 figures put bank-only loans at IDR 1,063 tn for one large bank and IDR 1,605.8 tn for another. The numbers in this story come from an open-source engine, `alm_ftp`, run on market data as of 30 November 2026. No event, decision or person here belongs to any real bank or regulator.

## The proposal

On a Tuesday morning the Head of Corporate Banking brings a request to the Asset and Liability Committee (ALCO). A toll-road operator wants IDR 2,500 bn for seven years, repaid in monthly instalments, at a fixed rate of 8.9%. That is about USD 136 mn at the JISDOR rate of IDR 18,392 per dollar on 30 November, and 0.16 percent of a book the size of the larger bank's. It is a large ticket but not a stretch.

The Head of Corporate Banking presents the margin. The bank's internal transfer price for loans is a single pooled rate, the average cost of the bank's funding, set at 2.3%. That figure is calibrated to a 3Q26 cost of funds reported for a large listed bank in a broker note, so it is a secondary-source proxy. Against it the loan earns 660 bp. In the first year that is IDR 165 bn, on a loan of IDR 2,500 bn.

The Head of Treasury asks to see the same loan priced on the bank's curve.

## What Treasury sees

The Head of Treasury has the Indonesian government bond curve from 30 November, bootstrapped from the PHEI yield curve, and a term liquidity premium for the bank's own funding. The bank's own funding spreads by tenor are not public, so the premium is calibrated to the market's price for AAA term funding that day: PHEI's AAA fair-yield spread over the government curve, 49 bp at one year rising to 71 bp at ten.

A seven-year loan repaid in instalments is not a seven-year liability. Its cash flows have an average life, measured as Macaulay duration, of 3.2 years. Matching them to the curve gives a base rate of 7.41%. The liquidity premium for the same cash-flow profile adds 52 bp. The matched transfer price is 7.93%.

The loan therefore earns Corporate Banking a margin of 97 bp, or IDR 24.2 bn in year one, not 660 bp. Treasury reports the difference between what it charges the loan and what it actually pays to fund it. Treasury funds in the wholesale market at a 6-month tenor, at about 7.02%, so under matched pricing it books a carry of IDR 22.9 bn. Under the pooled rate it would book a loss of IDR 117.9 bn.

The CFO is direct about what the two views mean. The bank earns the same total either way. Pooled pricing moves IDR 141 bn of year-one margin from Treasury to the unit that originates the loan, and shows it as Corporate Banking performance.

One caution on that comparison. The 2.3% pooled rate is an average that embeds a subsidy from cheap current and savings accounts, so Treasury's IDR 117.9 bn pooled loss is a transfer-pricing artefact and not an economic loss. Matched pricing does not destroy that value; it moves it to the deposit franchise. In the engine, CASA is credited 6.70% against a customer-rate proxy of 2.3%, a margin of 440 bp that the deposit-gathering unit now books (the customer rate is a proxy, so read this as an order of magnitude). Bank-level net interest income is unchanged. With a pool rate of 5.6%, the 6-month deposit rate, the pooled Corporate Banking margin is still 330 bp and Treasury's pooled result is IDR -35.4 bn, so the distortion does not depend on the choice of pool rate.

## The rate move

The Chief Risk Officer (CRO) points to the calendar. Bank Indonesia raised the BI-Rate by 25 bp to 6.00% on 18 November. Another move is plausible, and the CRO asks what a further 50 bp would do. The team runs the scenario with a stated assumption: the short end of the curve moves fully, and the effect fades with maturity.

Under the pooled rate, the transfer price follows the bank's cost of funds, which the team assumes moves by 50 percent of the BI-Rate change because so much of the funding is current and savings accounts, whose rates are sticky. For a +50 bp move:

| Year 1, IDR bn | Pooled FTP | Matched FTP |
|---|---|---|
| Corporate Banking margin, change | -6.25 | 0.0 |
| Treasury result, change (unhedged) | -6.32 | -12.57 |
| Bank total, change | -12.57 | -12.57 |

The bank total is the same in both columns, as it must be. What differs is who carries the exposure. Under the pooled rate, Corporate Banking absorbs part of a rate move on a loan whose customer rate is fixed. It cannot reprice the loan, cannot hedge it and was never asked to take a view on rates. Under matched pricing, Corporate Banking's margin does not move, and the entire sensitivity sits with Treasury. Treasury is the unit with the tools to manage it, through term funding or interest rate swaps, and the unit the CRO can set limits on.

The same scenario shows a pricing signal. If a new loan with the same profile were priced after the +50 bp move, its matched transfer price would rise by 26 bp, because the long end only partly follows the short end. The pooled rate would send a different signal, tied to the average funding mix instead of the loan's tenor.

## The floating-rate corollary

The Head of Corporate Banking asks whether the same rule applies to floating-rate loans, since the bank has many. The answer from the model is that it applies, with a twist. A five-year loan that reprices every 3 months carries little interest rate risk, so its base rate should come from that short tenor. Its liquidity need lasts five years, so its liquidity premium should come from the five-year tenor. The resulting transfer price is 7.06%. Charging it the five-year base rate instead would produce 8.18%. That is 111 bp too high, and it would make a sound floating-rate business look unprofitable.

## Decisions

The ALCO takes four decisions.

1. **Move to matched-maturity transfer pricing for all loans with a tenor above one year.** The base rate follows the repricing tenor, and the liquidity premium follows the contractual maturity or behavioural tenor. Owner: the CFO, with the Head of Treasury. Cost: reported Corporate Banking margin on this loan falls by IDR 141 bn in year one, from IDR 165 bn to IDR 24 bn. Business-unit targets need resetting before the change takes effect.
2. **Treasury manages the exposure it now owns.** Treasury proposes a pay-fixed interest rate swap, with a tenor of about 3 years to match the loan's duration. Pay-fixed at 7.29% against the 6.68% short rate it receives costs about IDR 15.4 bn a year in carry on the full IDR 2,500 bn. That estimate uses the government bond par rate as a stand-in for the swap rate, because no swap curve was available, and the quoted swap rate will differ. Owner: the Head of Treasury. The CRO sets the interest rate limit that triggers the hedge.
3. **Floating-rate loans take their base rate from the repricing tenor.** Owner: the Head of Treasury, with Finance implementing the change in the transfer pricing system. Cost: none in P&L terms, because it corrects a 111 bp overstatement.
4. **Corporate Banking approves the toll-road loan at 8.9%.** The matched margin of 97 bp is thin but positive. The Head of Corporate Banking owns the decision to seek cross-sell income to improve the economics, since interest margin alone will not.

## What the CRO takes away

The CRO notes in the minutes that the discussion would not have happened under the pooled rate, because the pooled report showed no problem to discuss. Matched-maturity pricing did not change the bank's economics. It changed who could see them and who was responsible.

The CRO also lists what the exercise did not settle. The liquidity premium uses the market-wide AAA spread, which includes some credit premium; it should be replaced with the bank's own funding costs by tenor. The pass-through of the BI-Rate to the curve and to the bank's funding is an assumption that Treasury should replace with the bank's own history. The hedge carry needs a real swap quote. Each is an action item for Treasury before the next ALCO.

*The engine behind these numbers is open source at [github.com/alfajr666/alm-yield-curve-ftp](https://github.com/alfajr666/alm-yield-curve-ftp). The technical write-up covers the curve construction and the data provenance.*
