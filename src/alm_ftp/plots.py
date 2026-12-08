"""Plotly figures. Muted palette, one accent per message."""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .curves import cc_to_compounding, forward_rates_cc, nss_zero

C_PAR, C_ZERO, C_FWD = "#6b7280", "#1d4ed8", "#d97706"
C_NSS, C_BAD = "#047857", "#b91c1c"
LAYOUT = dict(template="simple_white", font=dict(family="Arial", size=13), margin=dict(t=60))


def fig_curves(res: dict) -> go.Figure:
    cv = res["cv"]
    boot = cv["boot"]
    t = boot["t_years"]
    zero_sa = cc_to_compounding(boot["zero_cc"], 2)
    fwd = cc_to_compounding(forward_rates_cc(t, boot["df"]), 2)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=cv["node_t"],
            y=cv["node_par"] * 100,
            mode="markers+lines",
            name="Par yield (input)",
            line=dict(color=C_PAR),
        )
    )
    fig.add_trace(
        go.Scatter(x=t, y=zero_sa * 100, name="Zero rate (bootstrap)", line=dict(color=C_ZERO))
    )
    fig.add_trace(
        go.Scatter(
            x=t[1:],
            y=fwd * 100,
            name="Forward rate (between nodes)",
            line=dict(color=C_FWD, dash="dot"),
        )
    )
    fig.update_layout(
        title="SBN par, zero and forward curves, 30 Nov 2026",
        xaxis_title="Maturity (years)",
        yaxis_title="Rate (%, semi-annual)",
        **LAYOUT,
    )
    return fig


def fig_spline_vs_nss(res: dict) -> go.Figure:
    cv = res["cv"]
    boot = cv["boot"]
    t = boot["t_years"]
    z = boot["zero_cc"]
    sp = cv["spline"].zero(t)
    ns = nss_zero(t, cv["nss_params"])
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.65, 0.35], vertical_spacing=0.08
    )
    fig.add_trace(
        go.Scatter(
            x=t, y=z * 100, name="Bootstrap zero", mode="markers", marker=dict(color=C_PAR, size=5)
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(x=t, y=sp * 100, name="Cubic spline", line=dict(color=C_ZERO)), row=1, col=1
    )
    fig.add_trace(
        go.Scatter(x=t, y=ns * 100, name="NSS", line=dict(color=C_NSS, dash="dash")), row=1, col=1
    )
    fig.add_trace(
        go.Bar(x=t, y=(sp - z) * 1e4, name="Spline residual (bps)", marker_color=C_ZERO),
        row=2,
        col=1,
    )
    fig.add_trace(
        go.Bar(x=t, y=(ns - z) * 1e4, name="NSS residual (bps)", marker_color=C_NSS), row=2, col=1
    )
    fig.update_yaxes(title_text="Zero rate (% cc)", row=1, col=1)
    fig.update_yaxes(title_text="Residual (bps)", row=2, col=1)
    fig.update_xaxes(title_text="Maturity (years)", row=2, col=1)
    fig.update_layout(title="Cubic spline vs Nelson-Siegel-Svensson", barmode="group", **LAYOUT)
    return fig


def fig_tlp(res: dict) -> go.Figure:
    tlp, inputs = res["tlp"], res["inputs"]
    t = np.linspace(0.25, 30, 120)
    fs = inputs["funding_spreads"]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=t, y=tlp["fn"](t) * 1e4, name="TLP a + b ln(1+t)", line=dict(color=C_ZERO))
    )
    fig.add_trace(
        go.Scatter(
            x=fs["tenor_years"],
            y=fs["funding_spread_bps"],
            mode="markers",
            name="PHEI AAA spread over IGS, 30 Nov 2026",
            marker=dict(color=C_BAD, size=9),
        )
    )
    fig.update_layout(
        title="Term liquidity premium (ILLUSTRATIVE calibration inputs)",
        xaxis_title="Tenor (years)",
        yaxis_title="bps",
        **LAYOUT,
    )
    return fig


def fig_waterfall(res: dict) -> go.Figure:
    d = res["case"]["matched_decomposition"]
    cust = res["case"]["customer_rate_dec"]
    margin = cust - d["ftp_dec"]
    fig = go.Figure(
        go.Waterfall(
            x=["Customer rate", "Base rate (curve)", "TLP", "Corporate Banking margin"],
            measure=["absolute", "relative", "relative", "total"],
            y=[cust * 100, -d["base_rate_dec"] * 100, -d["tlp_dec"] * 100, margin * 100],
            text=[
                f"{cust*100:.2f}%",
                f"-{d['base_rate_dec']*100:.2f}%",
                f"-{d['tlp_dec']*100:.2f}%",
                f"{margin*1e4:.0f} bps",
            ],
            connector=dict(line=dict(color="#9ca3af")),
            increasing=dict(marker=dict(color=C_ZERO)),
            decreasing=dict(marker=dict(color=C_FWD)),
            totals=dict(marker=dict(color=C_NSS)),
        )
    )
    fig.update_layout(
        title="FTP decomposition, IDR 2,500 bn 7Y amortizing loan",
        yaxis_title="%",
        showlegend=False,
        **LAYOUT,
    )
    return fig


def fig_case_margins(res: dict) -> go.Figure:
    rows = res["case"]["rows"]
    x = [r["shock_bps"] for r in rows]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=x,
            y=[r["pooled"]["corp_banking_margin_bn"] for r in rows],
            name="Corporate Banking, pooled FTP",
            marker_color=C_BAD,
        )
    )
    fig.add_trace(
        go.Bar(
            x=x,
            y=[r["matched"]["corp_banking_margin_bn"] for r in rows],
            name="Corporate Banking, matched FTP",
            marker_color=C_ZERO,
        )
    )
    fig.add_trace(
        go.Bar(
            x=x,
            y=[r["pooled"]["treasury_pnl_bn"] for r in rows],
            name="Treasury, pooled FTP",
            marker_color="#fca5a5",
        )
    )
    fig.add_trace(
        go.Bar(
            x=x,
            y=[r["matched"]["treasury_pnl_bn"] for r in rows],
            name="Treasury, matched FTP",
            marker_color="#93c5fd",
        )
    )
    fig.update_layout(
        title="Year-1 margin by unit after a BI-Rate move (IDR bn)",
        xaxis_title="BI-Rate move (bps)",
        yaxis_title="IDR bn",
        barmode="group",
        **LAYOUT,
    )
    return fig
