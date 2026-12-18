"""Plotly figure builders kept separate from SQL and Streamlit UI code."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


GREEN = "#276749"
LIGHT_GREEN = "#9AE6B4"
CHART_TEXT = "#263B33"
PALETTE = ["#276749", "#38A169", "#68D391", "#A7F3D0", "#D9F99D", "#65A30D", "#15803D", "#166534"]


def _empty(title: str, message: str = "No records match the selected filters.") -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False, font={"color": CHART_TEXT, "size": 13})
    fig.update_layout(title=title, xaxis={"visible": False}, yaxis={"visible": False}, height=340)
    return fig


def _style(fig: go.Figure, *, height: int = 340) -> go.Figure:
    fig.update_layout(
        height=height, template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, Segoe UI, sans-serif", "color": CHART_TEXT},
        margin={"l": 20, "r": 20, "t": 55, "b": 20},
        title={"font": {"size": 17, "color": CHART_TEXT}},
        legend={"orientation": "h", "y": -0.22, "font": {"color": CHART_TEXT, "size": 13}},
        hoverlabel={"font": {"color": CHART_TEXT, "family": "Inter, Segoe UI, sans-serif", "size": 13}, "bgcolor": "#FFFFFF", "bordercolor": "#D5E3D9"},
    )
    fig.update_xaxes(title_font={"color": CHART_TEXT, "size": 14}, tickfont={"color": CHART_TEXT, "size": 13}, automargin=True)
    fig.update_yaxes(title_font={"color": CHART_TEXT, "size": 14}, tickfont={"color": CHART_TEXT, "size": 13}, automargin=True)
    fig.update_traces(textfont={"color": CHART_TEXT, "size": 12})
    fig.update_traces(cliponaxis=False, selector={"type": "bar"})
    fig.update_traces(cliponaxis=False, selector={"type": "scatter"})
    fig.update_traces(automargin=True, selector={"type": "pie"})
    if fig.layout.coloraxis:
        fig.update_coloraxes(colorbar={"title": {"font": {"color": CHART_TEXT, "size": 13}}, "tickfont": {"color": CHART_TEXT, "size": 12}})
    return fig


def monthly_trend(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Monthly gross revenue")
    frame = frame.copy()
    frame["period"] = frame["sales_year"].astype(str) + "-" + frame["sales_month"].astype(int).astype(str).str.zfill(2)
    fig = px.area(frame, x="period", y="gross_revenue", markers=True, color_discrete_sequence=[GREEN], title="Monthly gross revenue")
    fig.update_traces(line={"width": 3}, fillcolor="rgba(56,161,105,0.16)", hovertemplate="%{x}<br>Gross revenue: R$ %{y:,.2f}<extra></extra>")
    fig.update_xaxes(title=None, tickangle=-35)
    fig.update_yaxes(title="Gross revenue (BRL)", tickprefix="R$ ", separatethousands=True)
    return _style(fig, height=390)


def category_revenue(frame: pd.DataFrame, title: str = "Revenue by category") -> go.Figure:
    if frame.empty:
        return _empty(title)
    chart = frame.sort_values("gross_revenue", ascending=True)
    fig = px.bar(chart, x="gross_revenue", y="category", orientation="h", title=title, color_discrete_sequence=[GREEN], text_auto=".2s")
    fig.update_traces(textposition="outside", hovertemplate="%{y}<br>Gross revenue: R$ %{x:,.2f}<extra></extra>")
    fig.update_xaxes(title="Gross revenue (BRL)", tickprefix="R$ ", separatethousands=True)
    fig.update_yaxes(title=None)
    return _style(fig, height=max(340, min(620, 30 * len(chart) + 100)))


def status_donut(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Orders by status")
    fig = px.pie(frame, names="status_code", values="orders", hole=0.62, color_discrete_sequence=PALETTE, title="Orders by status")
    fig.update_traces(textposition="outside", textinfo="percent+label", hovertemplate="%{label}<br>Orders: %{value:,}<extra></extra>")
    return _style(fig)


def customer_frequency(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Customer purchase frequency")
    fig = px.bar(frame, x="purchase_frequency", y="customers", color="purchase_frequency", color_discrete_sequence=PALETTE, title="Customers by purchase frequency", text_auto=True)
    fig.update_traces(textposition="outside")
    fig.update_layout(showlegend=False)
    fig.update_xaxes(title=None)
    fig.update_yaxes(title="Distinct customer groups")
    return _style(fig)


def seller_revenue(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Top sellers by gross revenue")
    chart = frame.head(10).sort_values("gross_revenue", ascending=True).copy()
    chart["seller_label"] = chart["seller_id"].str.slice(0, 8) + " · " + chart["seller_city"].fillna("")
    fig = px.bar(chart, x="gross_revenue", y="seller_label", orientation="h", title="Top sellers by gross revenue", color_discrete_sequence=[GREEN])
    fig.update_xaxes(title="Gross revenue (BRL)", tickprefix="R$ ", separatethousands=True)
    fig.update_yaxes(title=None)
    return _style(fig, height=max(340, 30 * len(chart) + 100))


def review_distribution(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Review score distribution")
    fig = px.bar(frame, x="review_score", y="review_records", color="review_score", color_continuous_scale=["#F0FFF4", GREEN], title="Review score distribution")
    fig.update_coloraxes(showscale=False)
    fig.update_xaxes(title="Review score", dtick=1)
    fig.update_yaxes(title="Source review records")
    return _style(fig)


def payment_methods(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Payment method mix")
    fig = px.pie(frame, names="payment_type", values="payment_value", hole=0.58, color_discrete_sequence=PALETTE, title="Payment value by method")
    fig.update_traces(hovertemplate="%{label}<br>Payment value: R$ %{value:,.2f}<extra></extra>")
    return _style(fig)


def state_revenue(frame: pd.DataFrame) -> go.Figure:
    known = frame[frame.sales_state != "Unknown"].sort_values("gross_revenue", ascending=True) if not frame.empty else frame
    if known.empty:
        return _empty("Sales by customer state", "No resolved customer states match these filters.")
    fig = px.bar(known, x="gross_revenue", y="sales_state", orientation="h", title="Sales by resolved customer state", color_discrete_sequence=[GREEN])
    fig.update_xaxes(title="Gross revenue (BRL)", tickprefix="R$ ", separatethousands=True)
    fig.update_yaxes(title="Customer state")
    return _style(fig, height=max(340, 24 * len(known) + 100))


def geography_coverage(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return _empty("Geography resolution coverage")
    labels = frame.sales_state.replace({"Unknown": "Unknown geography", **{s: s for s in frame.sales_state if s != "Unknown"}})
    color_map = {"Unknown geography": "#CBD5E1"}
    fig = px.pie(frame, names=labels, values="sales_rows", hole=0.60, color=labels, color_discrete_map=color_map, color_discrete_sequence=PALETTE, title="Sales rows by geography coverage")
    fig.update_traces(sort=False, textposition="outside", textinfo="percent+label", hovertemplate="%{label}<br>Sales rows: %{value:,}<extra></extra>")
    return _style(fig)
