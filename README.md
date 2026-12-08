# alm-yield-curve-ftp

Project 1 of the ALM and Treasury portfolio. Bootstraps the Indonesian government bond (SBN) zero curve as of 30 November 2026, fits a cubic spline and a Nelson-Siegel-Svensson curve, adds a term liquidity premium, and prices loans and deposits with matched-maturity funds transfer pricing (FTP). A case study compares pooled-rate and matched-maturity FTP for a IDR 2,500 bn 7-year amortizing loan under BI-Rate moves.

![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/alfajr666/alm-yield-curve-ftp/blob/main/notebooks/yield_curve_and_ftp.ipynb)

Requires Python 3.12 or newer: the pinned numpy 2.5.3 and scipy 1.18.1 declare `Requires-Python >=3.12`.

**Data warning.** Market curve inputs are sourced (see `data/raw/SOURCES.md`; the yield curve is a secondary reproduction of the PHEI IGSYC). The term liquidity premium is calibrated to PHEI's AAA fair-yield spread over the government curve on 30 Nov 2026 (`data/raw/phei_rating_fair_yields_20261130.csv`), a market-wide proxy for bank term funding because no bank publishes its funding curve by tenor. Behavioural parameters (CASA core share, BI-Rate pass-through) remain stated assumptions. See `docs/DATA_GAPS.md`.

## Layout

| path | content |
|---|---|
| `src/alm_ftp/` | `curves.py` bootstrap, spline, NSS; `tlp.py`; `ftp.py`; `scenarios.py`; `pipeline.py`; `schemas.py`; `data.py`; `plots.py`; `params.py` |
| `data/raw/` | transcribed source data and `SOURCES.md` |
| `data/processed/` | decimal-rate CSVs consumed by the engine |
| `notebooks/yield_curve_and_ftp.ipynb` | executed walkthrough |
| `outputs/summary.json`, `outputs/figures/` | machine-readable contract output (consumed by P4) and figures |
| `docs/` | `METHODOLOGY.md`, `DATA_GAPS.md`, `DECISIONS.md`, `post1_technical.md`, `post2_executive.md` |

## Run

```
pip install -r requirements.txt && pip install -e .
python scripts/run_pipeline.py      # processed data -> outputs/summary.json + figures
pytest -q
flake8 src tests scripts && black --check src tests scripts
jupyter nbconvert --to notebook --execute --inplace notebooks/yield_curve_and_ftp.ipynb
```

## Licence

MIT, Gilang Fajar Wijayanto.
