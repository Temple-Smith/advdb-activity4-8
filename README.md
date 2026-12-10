# advdb-activity4-8 · Retail Data Warehouse (GL4)

**Group 8 · DBAD 4000 Advanced Databases · Week 12 Activity 4**

Prairie Pantry Grocers is a simulated four-store grocery chain in the Calgary area. This repository
combines its **sales**, **inventory** and **customer** extracts in a PostgreSQL **star schema**,
cleans them with a Python ETL, and reports on them in three Plotly dashboards.

| Deliverable | Where |
|---|---|
| Warehouse schema (SQL script) | [`sql/01_schema.sql`](sql/01_schema.sql) |
| Warehouse schema (diagram) | [`docs/schema_diagram.png`](docs/schema_diagram.png) (source: `docs/schema_diagram.dot`) |
| ETL code | [`etl/etl.py`](etl/etl.py) |
| Transformation log | [`docs/transformation_log.md`](docs/transformation_log.md) (written by the ETL on every run) |
| Analytical SQL | [`sql/02_analysis_queries.sql`](sql/02_analysis_queries.sql) |
| Access control | [`sql/03_security.sql`](sql/03_security.sql) |
| Dashboards (interactive) | [`dashboards/*.html`](dashboards/) (download and open in a browser) |
| Dashboard screenshots | [`docs/screenshots/`](docs/screenshots/) |
| Report (PDF) | [`report/advdb-activity4-8_report.pdf`](report/advdb-activity4-8_report.pdf) |

---

## Data source

The data was **simulated with the course starter script** `wk12_gl4_make_retail_data.py`
(copy in [`data_generator/`](data_generator/)). The only setting changed is **`TEAM_NUMBER = 8`**;
every other setting is the default:

| Setting | Value |
|---|---|
| `TEAM_NUMBER` | **8** (random seed 1208) |
| `COMPANY` | Prairie Pantry Grocers |
| `STORES` | S1 Downtown (Central), S2 Northgate (North), S3 Riverside (South), S4 Westhills (West) |
| `CATEGORIES` | Produce, Dairy, Bakery, Pantry, Household (20 products) |
| `CITIES` | Calgary, Airdrie, Cochrane, Okotoks, Chestermere |
| `N_CUSTOMERS` | 300 |
| `FIRST_DAY`, `N_WEEKS` | 2026-01-05, 12 weeks (to 2026-03-29) |
| `RECEIPTS_PER_STORE_PER_DAY` | (1, 4) |

The raw CSVs are committed in `data_generator/gl4_data/` so results can be reproduced exactly:
stores 4 · products 20 · customers 300 · sales 2,186 · inventory 960 rows.
No AI-generated data, TrailPeak data or in-class SQL was used.

## Tools

| Tool | Version | Used for |
|---|---|---|
| PostgreSQL | 18 (also tested on 16) | Data warehouse |
| Python | 3.11+ | ETL and dashboards |
| pandas | 2.2+ | Cleaning and transforms |
| psycopg2-binary | 2.9 | PostgreSQL connection, bulk `COPY` |
| Plotly + Kaleido | 6+ / 1+ | Interactive dashboards and PNG export |
| Graphviz | any | Schema diagram |
| ReportLab | 4+ | Building the PDF report |
| Git + GitHub | — | Version control and submission |

## Environment setup (Windows; macOS/Linux are the same apart from the `set` commands)

1. **Install PostgreSQL 18** from <https://www.postgresql.org/download/>. Keep the default port 5432
   and remember the password you give the `postgres` user.
2. **Install Python 3.11+** from <https://www.python.org/downloads/> and tick *Add python.exe to PATH*.
3. **Clone the repo and install the packages:**
   ```bat
   git clone https://github.com/<your-account>/advdb-activity4-8.git
   cd advdb-activity4-8
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. **Create the database** (in pgAdmin's Query Tool, or with psql):
   ```sql
   CREATE DATABASE retail_dw;
   ```
5. **Give the scripts your connection details.** They read the standard PostgreSQL environment variables:
   ```bat
   set PGHOST=localhost
   set PGPORT=5432
   set PGDATABASE=retail_dw
   set PGUSER=postgres
   set PGPASSWORD=your-postgres-password
   ```
   The password is set only in your terminal session and is never written to a file in the repo.

## Running it

```bat
:: (optional) regenerate the raw CSVs. They are already committed, and the output is identical
python data_generator/wk12_gl4_make_retail_data.py

:: 1. ETL: creates the schemas (runs sql/01_schema.sql), loads staging, cleans, loads the star schema
python etl/etl.py

:: 2. Dashboards: runs sql/02_analysis_queries.sql and writes dashboards/*.html + docs/screenshots/*.png
python dashboards/build_dashboards.py

:: 3. Access control: creates the etl_loader and analyst_reader roles
psql -d retail_dw -f sql/03_security.sql

:: 4. (optional) rebuild the schema diagram and the PDF report
dot -Tpng -Gdpi=170 docs/schema_diagram.dot -o docs/schema_diagram.png
python report/build_report.py
```

`etl.py` is **re-runnable**: each run drops and rebuilds the `staging` and `dw` schemas, so re-run
`03_security.sql` after it.

Expected ETL output:

```
dw.dim_date                    84 rows
dw.dim_store                    4 rows
dw.dim_product                 20 rows
dw.dim_customer               300 rows
dw.fact_sales                2144 rows
dw.fact_inventory_snapshot    960 rows
```

## Warehouse design (star schema)

![Star schema](docs/schema_diagram.png)

* **Two fact tables** sharing conformed dimensions (a small *fact constellation*):
  * `fact_sales`: one row per receipt line. PK `sale_line_id`; FKs to all four dimensions; measures
    `quantity`, `sales_amount`, `cost_amount`, `gross_margin`; `receipt_no` kept as a degenerate dimension.
  * `fact_inventory_snapshot`: a periodic snapshot, one row per product per store per Monday.
    Composite PK (`date_key`, `store_key`, `product_key`), each part also an FK.
* **Four dimensions:** `dim_date` (smart key `YYYYMMDD`), `dim_store`, `dim_product`, `dim_customer`,
  each with a surrogate key and the source's natural key kept as `UNIQUE`.
* A **`staging`** schema holds the raw CSV rows as text, so the original extract can be inspected and
  every clean-up can be traced.
* Supplier and category stay as columns in `dim_product` (star, not snowflake), because with
  20 products a separate table would only add joins.

## ETL and transformations

`etl/etl.py` follows **Extract → Stage → Transform → Load → Log**. The fixes and derived fields it
applies:

| # | Source | Problem / need | Fix or calculation | Rows |
|---|---|---|---|---|
| 1 | products | No margin field | `margin_pct = (list_price − unit_cost) / list_price × 100` | 20 |
| 2 | customers | City typed inconsistently (`calgary`, `CALGARY `) | Trim and Title Case | 67 |
| 3 | customers | Blank `loyalty_tier` | Set to `Unknown` (customer kept, gap flagged) | 19 |
| 4 | customers | No tenure | `tenure_days`, `tenure_band` from `joined_date` | 300 |
| 5 | sales | `sale_line_id` exported twice | Kept the first copy of each ID (all 42 were exact copies) | 42 |
| 6 | sales | Product codes like `p-012 ` | Trim and upper-case | 94 |
| 7 | sales | Returns are negative quantities | Kept (they reduce net sales) and flagged `is_return` | 64 |
| 8 | sales | No cost or amount fields | Joined `unit_cost` from products; derived `sales_amount`, `cost_amount`, `gross_margin` | 2,144 |
| 9 | inventory | No stock-status fields | Derived `below_reorder`, `is_stockout`, `restock_event` | 960 |
| 10 | dim_date | No calendar table | Generated one row per day with week, month, quarter and weekend attributes | 84 |

**Reconciliation checks** (run after loading): 2,144 distinct sale lines in staging = 2,144 rows in `fact_sales`;
net sales of $49,292.78 match between staging and the warehouse; 0 orphan foreign keys; cities reduced to 5 distinct values.

## Results

### Dashboard 1: Sales performance
![Sales dashboard](docs/screenshots/01_sales_dashboard.png)

### Dashboard 2: Inventory and restocking
![Inventory dashboard](docs/screenshots/02_inventory_dashboard.png)

### Dashboard 3: Customer segmentation and retention
![Customer dashboard](docs/screenshots/03_customer_dashboard.png)

**Key insights**
* Net sales of **$49,293** over 12 weeks at a **35.3%** gross margin; the average basket is $56.85 and 3% of lines are returns.
* **Downtown (Central)** leads with $13,755. **Northgate (North)** trails at $11,199, 19% lower.
* **Produce** is the top category ($13,058) and has the highest inventory turnover (1.53×). **Carrots 2 lb** is the top product.
* Products sat below their reorder point in **231** weekly snapshots, and **60%** of those had no restock that week. Produce is below reorder most often (28.8%).
* Bronze customers spend about the same per head as Gold ($185 vs $172), so the tiers don't currently separate high-value shoppers.
  Gold has the best retention (80% bought again in weeks 7–12).
* 18% of active customers visited only once, which makes them a target for a win-back offer.

*The data is simulated with random values, so these patterns show what the warehouse can answer, not real
business behaviour.*

## Cloud deployment and security (summary; full version in the PDF)
* **Cloud:** managed PostgreSQL (e.g., Neon, AWS RDS or Azure Database for PostgreSQL). CSV extracts land in object storage,
  a scheduled job runs `etl.py` nightly, and the BI tool connects with the read-only role.
* **Access control:** `sql/03_security.sql` creates `etl_loader` (writes) and `analyst_reader` (reads `dw` only,
  sees customers through a view with no names).
* **Encryption:** TLS for connections (`sslmode=require`) and provider-managed encryption at rest. Secrets are kept in
  environment variables or a secrets manager, never in Git.
* **Backups:** automated daily snapshots with point-in-time recovery, a weekly `pg_dump`, and a restore test each term.

## Repository layout
```
advdb-activity4-8/
├── README.md
├── requirements.txt
├── data_generator/   wk12_gl4_make_retail_data.py (TEAM_NUMBER = 8) + gl4_data/*.csv
├── sql/              01_schema.sql · 02_analysis_queries.sql · 03_security.sql
├── etl/              etl.py
├── dashboards/       build_dashboards.py + interactive *.html
├── docs/             schema_diagram.png/.dot · transformation_log.md · team.csv · screenshots/
└── report/           build_report.py · advdb-activity4-8_report.pdf
```

## Team
See the contribution table in the PDF report (source: [`docs/team.csv`](docs/team.csv)).

## AI assistance
Claude (Anthropic) was used to help draft code and documentation. The team reviewed, ran and verified all
outputs. No data was AI-generated.
