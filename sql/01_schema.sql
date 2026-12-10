-- =====================================================================
-- advdb-activity4-8 · Prairie Pantry Grocers retail data warehouse
-- Star schema for PostgreSQL (tested on PostgreSQL 16; runs on 18)
--
--   staging.*  raw CSV rows, loaded as text exactly as extracted
--   dw.*       cleaned star schema: 4 dimensions + 2 fact tables
--
-- Run:  psql -d retail_dw -f sql/01_schema.sql
-- =====================================================================

DROP SCHEMA IF EXISTS dw CASCADE;
DROP SCHEMA IF EXISTS staging CASCADE;
CREATE SCHEMA staging;
CREATE SCHEMA dw;

-- ---------------------------------------------------------------------
-- STAGING: one table per source file, every column TEXT (no cleaning yet)
-- ---------------------------------------------------------------------
CREATE TABLE staging.stores    (store_code TEXT, store_name TEXT, region TEXT);
CREATE TABLE staging.products  (product_code TEXT, product_name TEXT, category TEXT, supplier TEXT,
                                unit_cost TEXT, list_price TEXT);
CREATE TABLE staging.customers (customer_id TEXT, first_name TEXT, last_name TEXT, city TEXT,
                                loyalty_tier TEXT, joined_date TEXT);
CREATE TABLE staging.sales     (sale_line_id TEXT, sale_date TEXT, store_code TEXT, receipt_no TEXT,
                                customer_id TEXT, product_code TEXT, quantity TEXT, unit_price TEXT);
CREATE TABLE staging.inventory (snapshot_date TEXT, store_code TEXT, product_code TEXT, on_hand TEXT,
                                reorder_point TEXT, units_restocked TEXT);

-- ---------------------------------------------------------------------
-- DIMENSIONS
-- ---------------------------------------------------------------------
CREATE TABLE dw.dim_date (
    date_key        INTEGER     PRIMARY KEY,          -- YYYYMMDD, e.g. 20260105
    full_date       DATE        NOT NULL UNIQUE,
    day_of_week     SMALLINT    NOT NULL,             -- 1 = Monday ... 7 = Sunday (ISO)
    day_name        VARCHAR(9)  NOT NULL,
    is_weekend      BOOLEAN     NOT NULL,
    week_start      DATE        NOT NULL,             -- Monday of that week
    week_of_period  SMALLINT    NOT NULL,             -- 1..12 within the extract
    month_num       SMALLINT    NOT NULL,
    month_name      VARCHAR(9)  NOT NULL,
    quarter         SMALLINT    NOT NULL,
    year            SMALLINT    NOT NULL
);

CREATE TABLE dw.dim_store (
    store_key       SERIAL      PRIMARY KEY,          -- surrogate key
    store_code      VARCHAR(10) NOT NULL UNIQUE,      -- natural key from source
    store_name      VARCHAR(50) NOT NULL,
    region          VARCHAR(20) NOT NULL
);

CREATE TABLE dw.dim_product (
    product_key     SERIAL       PRIMARY KEY,
    product_code    VARCHAR(10)  NOT NULL UNIQUE,
    product_name    VARCHAR(60)  NOT NULL,
    category        VARCHAR(30)  NOT NULL,
    supplier        VARCHAR(50)  NOT NULL,
    unit_cost       NUMERIC(8,2) NOT NULL CHECK (unit_cost >= 0),
    list_price      NUMERIC(8,2) NOT NULL CHECK (list_price >= 0),
    margin_pct      NUMERIC(5,2) NOT NULL              -- derived: (price - cost) / price * 100
);

CREATE TABLE dw.dim_customer (
    customer_key    SERIAL      PRIMARY KEY,
    customer_id     INTEGER     NOT NULL UNIQUE,
    first_name      VARCHAR(30) NOT NULL,
    last_name       VARCHAR(30) NOT NULL,
    city            VARCHAR(30) NOT NULL,             -- standardised to Title Case
    loyalty_tier    VARCHAR(10) NOT NULL CHECK (loyalty_tier IN ('Bronze','Silver','Gold','Unknown')),
    joined_date     DATE        NOT NULL,
    tenure_days     INTEGER     NOT NULL,             -- derived: days from joined_date to start of extract
    tenure_band     VARCHAR(12) NOT NULL              -- derived: '< 1 year', '1-2 years', '2+ years'
);

-- ---------------------------------------------------------------------
-- FACTS
-- ---------------------------------------------------------------------
-- Grain: one row per item line on a receipt (returns are negative quantity)
CREATE TABLE dw.fact_sales (
    sale_line_id    INTEGER       PRIMARY KEY,        -- degenerate key from source; duplicates removed in ETL
    date_key        INTEGER       NOT NULL REFERENCES dw.dim_date(date_key),
    store_key       INTEGER       NOT NULL REFERENCES dw.dim_store(store_key),
    product_key     INTEGER       NOT NULL REFERENCES dw.dim_product(product_key),
    customer_key    INTEGER       NOT NULL REFERENCES dw.dim_customer(customer_key),
    receipt_no      INTEGER       NOT NULL,           -- degenerate dimension
    quantity        SMALLINT      NOT NULL,
    unit_price      NUMERIC(8,2)  NOT NULL,
    unit_cost       NUMERIC(8,2)  NOT NULL,           -- copied from product at load time
    sales_amount    NUMERIC(10,2) NOT NULL,           -- derived: quantity * unit_price
    cost_amount     NUMERIC(10,2) NOT NULL,           -- derived: quantity * unit_cost
    gross_margin    NUMERIC(10,2) NOT NULL,           -- derived: sales_amount - cost_amount
    is_return       BOOLEAN       NOT NULL            -- derived: quantity < 0
);

-- Grain: one row per product per store per Monday snapshot (periodic snapshot fact)
CREATE TABLE dw.fact_inventory_snapshot (
    date_key        INTEGER  NOT NULL REFERENCES dw.dim_date(date_key),
    store_key       INTEGER  NOT NULL REFERENCES dw.dim_store(store_key),
    product_key     INTEGER  NOT NULL REFERENCES dw.dim_product(product_key),
    on_hand         SMALLINT NOT NULL CHECK (on_hand >= 0),
    reorder_point   SMALLINT NOT NULL,
    units_restocked SMALLINT NOT NULL,
    below_reorder   BOOLEAN  NOT NULL,                -- derived: on_hand < reorder_point
    is_stockout     BOOLEAN  NOT NULL,                -- derived: on_hand = 0
    restock_event   BOOLEAN  NOT NULL,                -- derived: units_restocked > 0
    PRIMARY KEY (date_key, store_key, product_key)
);

-- Indexes on fact foreign keys for typical slice-and-dice queries
CREATE INDEX ix_sales_date     ON dw.fact_sales(date_key);
CREATE INDEX ix_sales_store    ON dw.fact_sales(store_key);
CREATE INDEX ix_sales_product  ON dw.fact_sales(product_key);
CREATE INDEX ix_sales_customer ON dw.fact_sales(customer_key);
CREATE INDEX ix_inv_product    ON dw.fact_inventory_snapshot(product_key);
CREATE INDEX ix_inv_store      ON dw.fact_inventory_snapshot(store_key);
