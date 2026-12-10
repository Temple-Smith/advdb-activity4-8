"""build_dashboards.py — three Plotly dashboards built from the dw star schema.

Runs every query in sql/02_analysis_queries.sql by name, then writes for each dashboard:
  dashboards/<name>.html          interactive (hover tooltips, zoom, legend toggle)
  docs/screenshots/<name>.png     static screenshot for the README and PDF report

Uses the same PG* environment variables as etl/etl.py.   Run:  python dashboards/build_dashboards.py
"""
import os
import re
import warnings
from decimal import Decimal
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import psycopg2
from plotly.subplots import make_subplots

warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy")

ROOT = Path(__file__).resolve().parent.parent
QUERIES = ROOT / "sql" / "02_analysis_queries.sql"
SHOTS = ROOT / "docs" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

# Categorical colours, assigned in fixed order (validated colour-blind-safe order)
C = ["#257de0", "#f47230", "#00b894", "#f2a600"]
REGION_COLOR = {"Central": C[0], "North": C[1], "South": C[2], "West": C[3]}
BAR = C[0]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def load_queries():
	text = QUERIES.read_text()
	parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
	return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def run_all():
	conn = psycopg2.connect(host=os.getenv("PGHOST", "localhost"), port=os.getenv("PGPORT", "5432"),
	                        dbname=os.getenv("PGDATABASE", "retail_dw"), user=os.getenv("PGUSER", "postgres"),
	                        password=os.getenv("PGPASSWORD") or None)
	out = {name: pd.read_sql(sql, conn) for name, sql in load_queries().items()}
	conn.close()
	for df in out.values():  # NUMERIC columns arrive as Decimal; make them floats for plotting
		for col in df.columns:
			if len(df) and isinstance(df[col].iloc[0], Decimal):
				df[col] = df[col].astype(float)
	return out


def style(fig, title, subtitle):
	fig.update_layout(
		title=dict(text=f"<b>{title}</b><br><span style='font-size:13px;color:{INK2}'>{subtitle}</span>",
		           x=0.01, y=0.975, font=dict(size=20, color=INK)),
		font=dict(family="Inter, Segoe UI, Arial, sans-serif", size=12, color=INK),
		paper_bgcolor="white", plot_bgcolor="white", width=1400, height=900,
		margin=dict(t=120, l=70, r=40, b=60), bargap=0.35,
		legend=dict(orientation="h", y=1.07, x=0.0, xanchor="left", font=dict(size=12)),
		hoverlabel=dict(bgcolor="white", font=dict(color=INK)),
	)
	fig.update_xaxes(showgrid=False, linecolor="#bbbbbb", ticks="", tickfont=dict(color=INK2))
	fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor="#bbbbbb", tickfont=dict(color=INK2))
	for a in fig.layout.annotations:  # subplot titles
		a.font = dict(size=14, color=INK)
	return fig


def bars(fig, x, y, row, col, fmt, orient="v", hover=""):
	text = [fmt.format(v) for v in (y if orient == "v" else x)]
	fig.add_trace(go.Bar(x=x, y=y, orientation=orient, marker=dict(color=BAR, cornerradius=4),
	                     text=text, textposition="outside", cliponaxis=False, textfont=dict(color=INK, size=11),
	                     hovertemplate=hover + "<extra></extra>", showlegend=False), row=row, col=col)


def save(fig, name):
	fig.write_html(ROOT / "dashboards" / f"{name}.html", include_plotlyjs="cdn")
	fig.write_image(SHOTS / f"{name}.png", scale=2)
	print(f"  {name}: dashboards/{name}.html + docs/screenshots/{name}.png")


def sales_dashboard(q):
	k = q["kpis"].iloc[0]
	fig = make_subplots(rows=2, cols=2, vertical_spacing=0.16, horizontal_spacing=0.12,
	                    subplot_titles=("Weekly net sales by region ($)", "Net sales by category ($)",
	                                    "Top 10 products by net sales ($)", "Net sales by store ($)"))
	w = q["weekly_sales_by_region"]
	for region, color in REGION_COLOR.items():
		d = w[w.region == region]
		fig.add_trace(go.Scatter(x=d.week_start, y=d.net_sales, name=region, mode="lines+markers",
		                         line=dict(color=color, width=2), marker=dict(size=8, line=dict(color="white", width=2)),
		                         hovertemplate=f"{region}<br>Week of %{{x|%b %d}}<br>$%{{y:,.0f}}<extra></extra>"),
		              row=1, col=1)
	c = q["sales_by_category"]
	bars(fig, c.category, c.net_sales, 1, 2, "${:,.0f}", hover="%{x}<br>$%{y:,.2f}")
	t = q["top_products"].iloc[::-1]
	bars(fig, t.net_sales, t.product_name, 2, 1, "${:,.0f}", orient="h", hover="%{y}<br>$%{x:,.2f}")
	s = q["sales_by_region"]
	labels = s.store_name + " (" + s.region + ")"
	bars(fig, labels, s.net_sales, 2, 2, "${:,.0f}", hover="%{x}<br>$%{y:,.2f}")
	fig.update_yaxes(rangemode="tozero", row=1, col=1)
	fig.update_xaxes(range=[0, t.net_sales.max() * 1.15], row=2, col=1)
	fig.update_yaxes(range=[0, c.net_sales.max() * 1.15], row=1, col=2)
	fig.update_yaxes(range=[0, s.net_sales.max() * 1.15], row=2, col=2)
	sub = (f"Prairie Pantry Grocers · Jan 5 – Mar 29, 2026 · Net sales ${k.net_sales:,.0f} · Gross margin {k.margin_pct:.1f}% · "
	       f"{int(k.receipts):,} receipts · Avg basket ${k.avg_basket:,.2f} · Returns {k.return_line_pct:.1f}% of lines")
	save(style(fig, "Sales performance", sub), "01_sales_dashboard")


def inventory_dashboard(q):
	inv = q["inventory_turnover_by_category"]
	st = q["restock_by_store"]
	wk = q["below_reorder_weekly"]
	fig = make_subplots(rows=2, cols=2, vertical_spacing=0.16, horizontal_spacing=0.12,
	                    subplot_titles=("Inventory turnover by category (units sold ÷ avg units on hand, 12 weeks)",
	                                    "Restock events by store (weekly snapshots with units restocked)",
	                                    "Product-store pairs below reorder point, by week",
	                                    "Share of snapshots below reorder point, by category (%)"))
	bars(fig, inv.category, inv.turnover, 1, 1, "{:.2f}×", hover="%{x}<br>Turnover %{y:.2f}")
	bars(fig, st.store_name + " (" + st.region + ")", st.restock_events, 1, 2, "{:.0f}", hover="%{x}<br>%{y} restocks")
	fig.add_trace(go.Scatter(x=wk.week_start, y=wk.below_reorder, name="Below reorder point", mode="lines+markers",
	                         line=dict(color=C[0], width=2), marker=dict(size=8, line=dict(color="white", width=2)),
	                         hovertemplate="Week of %{x|%b %d}<br>%{y} below reorder<extra></extra>"), row=2, col=1)
	fig.add_trace(go.Scatter(x=wk.week_start, y=wk.below_reorder_not_restocked, name="…and not restocked that week",
	                         mode="lines+markers", line=dict(color=C[1], width=2),
	                         marker=dict(size=8, line=dict(color="white", width=2)),
	                         hovertemplate="Week of %{x|%b %d}<br>%{y} below reorder, not restocked<extra></extra>"),
	              row=2, col=1)
	inv2 = inv.sort_values("pct_below_reorder", ascending=False)
	bars(fig, inv2.category, inv2.pct_below_reorder, 2, 2, "{:.1f}%", hover="%{x}<br>%{y:.1f}% of snapshots")
	fig.update_yaxes(range=[0, inv.turnover.max() * 1.18], row=1, col=1)
	fig.update_yaxes(range=[0, st.restock_events.max() * 1.18], row=1, col=2)
	fig.update_yaxes(range=[0, wk.below_reorder.max() * 1.3], row=2, col=1)  # headroom for the legend
	fig.update_yaxes(range=[0, inv.pct_below_reorder.max() * 1.18], row=2, col=2)
	tot_below = int(wk.below_reorder.sum()); tot_unaddr = int(wk.below_reorder_not_restocked.sum())
	sub = (f"Weekly Monday snapshots · 4 stores × 20 products × 12 weeks · {tot_below} below-reorder snapshots, "
	       f"{tot_unaddr} ({tot_unaddr / tot_below:.0%}) with no restock that week · {int(inv.stockouts.sum())} stock-outs")
	fig = style(fig, "Inventory & restocking", sub)
	fig.update_layout(legend=dict(y=0.40, x=0.01, bgcolor="rgba(255,255,255,0.85)"))  # sits on its own (bottom-left) chart
	save(fig, "02_inventory_dashboard")


def customer_dashboard(q):
	t = q["tier_segments"]
	r = q["retention_by_tier"]
	v = q["visit_frequency"]
	city = q["sales_by_city"]
	fig = make_subplots(rows=2, cols=2, vertical_spacing=0.16, horizontal_spacing=0.12,
	                    subplot_titles=("Net sales per customer by loyalty tier ($)",
	                                    "Retention: weeks 1–6 buyers who bought again in weeks 7–12 (%)",
	                                    "Customers by number of visits (receipts) in 12 weeks",
	                                    "Net sales by customer city ($)"))
	bars(fig, t.loyalty_tier, t.sales_per_customer, 1, 1, "${:,.0f}", hover="%{x}<br>$%{y:,.2f} per customer")
	bars(fig, r.loyalty_tier, r.retention_pct, 1, 2, "{:.1f}%", hover="%{x}<br>%{y:.1f}% retained")
	fig.data[-1].text = [f"{p:.1f}% (n={n})" for p, n in zip(r.retention_pct, r.active_weeks_1_6)]
	bars(fig, v.visits, v.customers, 2, 1, "{:.0f}", hover="%{x} visits<br>%{y} customers")
	bars(fig, city.city, city.net_sales, 2, 2, "${:,.0f}", hover="%{x}<br>$%{y:,.2f}")
	fig.update_yaxes(range=[0, t.sales_per_customer.max() * 1.18], row=1, col=1)
	fig.update_yaxes(range=[0, 100], row=1, col=2)
	fig.update_yaxes(range=[0, v.customers.max() * 1.18], row=2, col=1)
	fig.update_yaxes(range=[0, city.net_sales.max() * 1.18], row=2, col=2)
	fig.update_xaxes(type="category", row=2, col=1)
	active = int(t.customers.sum())
	one_visit = int(v.loc[v.visits == "1", "customers"].sum())
	sub = (f"{active} of 300 customers bought in the period · {one_visit} ({one_visit / active:.0%}) visited only once · "
	       f"{int(t.loc[t.loyalty_tier == 'Unknown', 'customers'].sum())} active customers have no loyalty tier on file")
	save(style(fig, "Customer segmentation & retention", sub), "03_customer_dashboard")


if __name__ == "__main__":
	q = run_all()
	sales_dashboard(q)
	inventory_dashboard(q)
	customer_dashboard(q)
	print("Dashboards complete.")
