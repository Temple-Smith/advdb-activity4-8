"""etl.py — Extract, transform and load the Prairie Pantry Grocers CSVs into the PostgreSQL star schema.

Steps
  1. EXTRACT   read the five CSVs from data_generator/gl4_data/ and copy them, untouched, into staging.*
  2. TRANSFORM clean the messy fields and build derived columns (pandas)
  3. LOAD      insert dimensions first, then facts, into dw.*
  4. LOG       write docs/transformation_log.md with how many rows each fix touched

Connection settings come from environment variables (defaults in brackets):
  PGHOST [localhost]  PGPORT [5432]  PGDATABASE [retail_dw]  PGUSER [postgres]  PGPASSWORD [none]

Run from the repository root:   python etl/etl.py
"""
import io
import os
from pathlib import Path

import pandas as pd
import psycopg2

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data_generator" / "gl4_data"
SCHEMA_SQL = ROOT / "sql" / "01_schema.sql"
LOG_PATH = ROOT / "docs" / "transformation_log.md"

log = []  # (step, source, problem, fix, rows_affected)


def note(source, problem, fix, rows):
	log.append((len(log) + 1, source, problem, fix, int(rows)))
	print(f"  [{source}] {fix}: {rows} rows")


def connect():
	return psycopg2.connect(
		host=os.getenv("PGHOST", "localhost"),
		port=os.getenv("PGPORT", "5432"),
		dbname=os.getenv("PGDATABASE", "retail_dw"),
		user=os.getenv("PGUSER", "postgres"),
		password=os.getenv("PGPASSWORD") or None,
	)


def copy_df(cur, df, table):
	"""Bulk-load a DataFrame into a table with COPY (fast, and keeps text exactly as-is)."""
	buf = io.StringIO()
	df.to_csv(buf, index=False, header=False)
	buf.seek(0)
	cols = ",".join(df.columns)
	cur.copy_expert(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv, NULL '\\N')", buf)


# ------------------------------------------------------------------ 1. EXTRACT
def extract():
	print("1. Extract")
	raw = {}
	for name in ["stores", "products", "customers", "sales", "inventory"]:
		# dtype=str + keep_default_na=False: read every value exactly as typed (blanks stay "")
		raw[name] = pd.read_csv(RAW / f"{name}.csv", dtype=str, keep_default_na=False)
		print(f"  {name:<10} {len(raw[name]):>5} rows")
	return raw


# ------------------------------------------------------------------ 2. TRANSFORM
def transform(raw):
	print("2. Transform")
	stores = raw["stores"].copy()
	products = raw["products"].copy()
	customers = raw["customers"].copy()
	sales = raw["sales"].copy()
	inventory = raw["inventory"].copy()

	# --- stores
	stores = stores.apply(lambda s: s.str.strip())

	# --- products: types + derived margin
	products["product_code"] = products["product_code"].str.strip().str.upper()
	products["unit_cost"] = products["unit_cost"].astype(float)
	products["list_price"] = products["list_price"].astype(float)
	products["margin_pct"] = ((products["list_price"] - products["unit_cost"]) / products["list_price"] * 100).round(2)
	note("products", "No margin field in source", "Derived margin_pct = (list_price - unit_cost) / list_price * 100", len(products))

	# --- customers: messy cities, blank tiers, tenure
	before = customers["city"]
	customers["city"] = customers["city"].str.strip().str.title()
	note("customers", 'City typed inconsistently ("calgary", "CALGARY ")', "Trimmed spaces and converted city to Title Case",
	     (before != customers["city"]).sum())

	blank_tier = customers["loyalty_tier"].str.strip() == ""
	customers.loc[blank_tier, "loyalty_tier"] = "Unknown"
	note("customers", "Blank loyalty_tier", "Replaced blank tier with 'Unknown' (kept the customer, flagged the gap)", blank_tier.sum())

	customers["customer_id"] = customers["customer_id"].astype(int)
	customers["joined_date"] = pd.to_datetime(customers["joined_date"])
	period_start = pd.to_datetime(sales["sale_date"]).min()
	customers["tenure_days"] = (period_start - customers["joined_date"]).dt.days
	customers["tenure_band"] = pd.cut(customers["tenure_days"], bins=[-1, 364, 729, 100000],
	                                  labels=["< 1 year", "1-2 years", "2+ years"]).astype(str)
	note("customers", "No tenure field in source", "Derived tenure_days (joined_date to first sale date) and tenure_band", len(customers))

	# --- sales: duplicates, product codes, types, derived amounts
	dup_mask = sales.duplicated(subset=["sale_line_id"], keep="first")
	exact_dups = sales.duplicated(keep="first").sum()
	sales = sales[~dup_mask].copy()
	note("sales", f"sale_line_id exported twice ({exact_dups} of {dup_mask.sum()} were exact copies)",
	     "Removed duplicate lines, kept the first occurrence of each sale_line_id", dup_mask.sum())

	messy = sales["product_code"] != sales["product_code"].str.strip().str.upper()
	sales["product_code"] = sales["product_code"].str.strip().str.upper()
	note("sales", 'Product code with stray space / lower case ("p-012 ")', "Trimmed and upper-cased product_code", messy.sum())

	sales["sale_line_id"] = sales["sale_line_id"].astype(int)
	sales["receipt_no"] = sales["receipt_no"].astype(int)
	sales["customer_id"] = sales["customer_id"].astype(int)
	sales["quantity"] = sales["quantity"].astype(int)
	sales["unit_price"] = sales["unit_price"].astype(float)
	sales["sale_date"] = pd.to_datetime(sales["sale_date"])

	sales["is_return"] = sales["quantity"] < 0
	note("sales", "Returns stored as negative quantity", "Kept returns (they reduce revenue) and flagged them with is_return",
	     sales["is_return"].sum())

	sales = sales.merge(products[["product_code", "unit_cost"]], on="product_code", how="left", validate="many_to_one")
	unmatched = sales["unit_cost"].isna().sum()
	if unmatched:
		raise ValueError(f"{unmatched} sales lines have a product_code not in products.csv")
	sales["sales_amount"] = (sales["quantity"] * sales["unit_price"]).round(2)
	sales["cost_amount"] = (sales["quantity"] * sales["unit_cost"]).round(2)
	sales["gross_margin"] = (sales["sales_amount"] - sales["cost_amount"]).round(2)
	note("sales", "Only quantity and unit price in source", "Joined unit_cost from products; derived sales_amount, cost_amount, gross_margin",
	     len(sales))

	# --- inventory: types + flags
	inventory["product_code"] = inventory["product_code"].str.strip().str.upper()
	for c in ["on_hand", "reorder_point", "units_restocked"]:
		inventory[c] = inventory[c].astype(int)
	inventory["snapshot_date"] = pd.to_datetime(inventory["snapshot_date"])
	inventory["below_reorder"] = inventory["on_hand"] < inventory["reorder_point"]
	inventory["is_stockout"] = inventory["on_hand"] == 0
	inventory["restock_event"] = inventory["units_restocked"] > 0
	note("inventory", "No stock-status fields in source", "Derived below_reorder, is_stockout and restock_event flags", len(inventory))

	# --- date dimension covering every sale and snapshot date
	first = min(sales["sale_date"].min(), inventory["snapshot_date"].min())
	last = max(sales["sale_date"].max(), inventory["snapshot_date"].max())
	d = pd.DataFrame({"full_date": pd.date_range(first, last, freq="D")})
	d["date_key"] = d["full_date"].dt.strftime("%Y%m%d").astype(int)
	d["day_of_week"] = d["full_date"].dt.dayofweek + 1
	d["day_name"] = d["full_date"].dt.day_name()
	d["is_weekend"] = d["day_of_week"] >= 6
	d["week_start"] = d["full_date"] - pd.to_timedelta(d["day_of_week"] - 1, unit="D")
	d["week_of_period"] = ((d["week_start"] - d["week_start"].min()).dt.days // 7 + 1)
	d["month_num"] = d["full_date"].dt.month
	d["month_name"] = d["full_date"].dt.month_name()
	d["quarter"] = d["full_date"].dt.quarter
	d["year"] = d["full_date"].dt.year
	note("dim_date", "No calendar table in source", "Generated one row per day with week, month, quarter and weekend attributes", len(d))

	return stores, products, customers, sales, inventory, d


# ------------------------------------------------------------------ 3. LOAD
def load(raw, stores, products, customers, sales, inventory, dates):
	print("3. Load")
	conn = connect()
	conn.autocommit = False
	with conn, conn.cursor() as cur:
		cur.execute(SCHEMA_SQL.read_text())

		for name, df in raw.items():
			copy_df(cur, df, f"staging.{name}")

		dcols = ["date_key", "full_date", "day_of_week", "day_name", "is_weekend", "week_start", "week_of_period",
		         "month_num", "month_name", "quarter", "year"]
		copy_df(cur, dates[dcols], "dw.dim_date")
		copy_df(cur, stores[["store_code", "store_name", "region"]], "dw.dim_store")
		copy_df(cur, products[["product_code", "product_name", "category", "supplier", "unit_cost", "list_price", "margin_pct"]],
		        "dw.dim_product")
		copy_df(cur, customers[["customer_id", "first_name", "last_name", "city", "loyalty_tier", "joined_date",
		                        "tenure_days", "tenure_band"]], "dw.dim_customer")

		# look up surrogate keys
		keys = {}
		for tbl, nat, sk in [("dim_store", "store_code", "store_key"), ("dim_product", "product_code", "product_key"),
		                     ("dim_customer", "customer_id", "customer_key")]:
			cur.execute(f"SELECT {nat}, {sk} FROM dw.{tbl}")
			keys[nat] = dict(cur.fetchall())

		f = sales.copy()
		f["date_key"] = f["sale_date"].dt.strftime("%Y%m%d").astype(int)
		f["store_key"] = f["store_code"].map(keys["store_code"])
		f["product_key"] = f["product_code"].map(keys["product_code"])
		f["customer_key"] = f["customer_id"].map(keys["customer_id"])
		copy_df(cur, f[["sale_line_id", "date_key", "store_key", "product_key", "customer_key", "receipt_no", "quantity",
		                "unit_price", "unit_cost", "sales_amount", "cost_amount", "gross_margin", "is_return"]],
		        "dw.fact_sales")

		i = inventory.copy()
		i["date_key"] = i["snapshot_date"].dt.strftime("%Y%m%d").astype(int)
		i["store_key"] = i["store_code"].map(keys["store_code"])
		i["product_key"] = i["product_code"].map(keys["product_code"])
		copy_df(cur, i[["date_key", "store_key", "product_key", "on_hand", "reorder_point", "units_restocked",
		                "below_reorder", "is_stockout", "restock_event"]], "dw.fact_inventory_snapshot")

		for t in ["dim_date", "dim_store", "dim_product", "dim_customer", "fact_sales", "fact_inventory_snapshot"]:
			cur.execute(f"SELECT COUNT(*) FROM dw.{t}")
			print(f"  dw.{t:<24} {cur.fetchone()[0]:>5} rows")
	conn.close()


# ------------------------------------------------------------------ 4. LOG
def write_log():
	lines = ["# Transformation log", "",
	         "Generated by `etl/etl.py` on every run, so the row counts always match the loaded data.", "",
	         "| # | Source | Problem found | Fix / calculation | Rows affected |",
	         "|---|---|---|---|---|"]
	lines += [f"| {n} | {s} | {p} | {f} | {r:,} |" for n, s, p, f, r in log]
	LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
	LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
	print(f"4. Log written to {LOG_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
	raw = extract()
	tables = transform(raw)
	load(raw, *tables)
	write_log()
	print("ETL complete.")
