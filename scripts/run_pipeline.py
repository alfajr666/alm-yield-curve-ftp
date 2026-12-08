"""One command: processed data -> outputs/summary.json + figures.

Usage: python scripts/run_pipeline.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from alm_ftp import plots  # noqa: E402
from alm_ftp.data import build_processed, load_inputs, write_json  # noqa: E402
from alm_ftp.pipeline import build_summary, run_all  # noqa: E402


def main() -> None:
    build_processed(ROOT / "data" / "raw", ROOT / "data" / "processed")
    res = run_all(load_inputs(ROOT / "data" / "processed"))
    summary = build_summary(res)
    write_json(summary, ROOT / "outputs" / "summary.json")
    figs = {
        "01_par_zero_forward": plots.fig_curves(res),
        "02_spline_vs_nss": plots.fig_spline_vs_nss(res),
        "03_tlp_curve": plots.fig_tlp(res),
        "04_ftp_waterfall": plots.fig_waterfall(res),
        "05_case_margins": plots.fig_case_margins(res),
    }
    out = ROOT / "outputs" / "figures"
    out.mkdir(parents=True, exist_ok=True)
    for name, fig in figs.items():
        fig.write_html(out / f"{name}.html", include_plotlyjs="cdn")
        try:
            fig.write_image(out / f"{name}.png", width=1000, height=600)
        except Exception as exc:  # kaleido missing: HTML export is sufficient
            print(f"PNG export skipped for {name}: {type(exc).__name__}")
    print("wrote outputs/summary.json and", len(figs), "figures")


if __name__ == "__main__":
    main()
