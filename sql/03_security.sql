-- =====================================================================
-- Access control for the warehouse (least privilege).
--   etl_loader     : runs etl/etl.py; may write staging and dw
--   analyst_reader : BI / dashboards; read-only, and cannot see customer names
-- Run after 01_schema.sql and the ETL:  psql -d retail_dw -f sql/03_security.sql
-- Passwords are placeholders: set real ones with \password, never commit them.
-- =====================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'etl_loader') THEN
        CREATE ROLE etl_loader LOGIN PASSWORD 'change-me';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analyst_reader') THEN
        CREATE ROLE analyst_reader LOGIN PASSWORD 'change-me';
    END IF;
END $$;

-- Nobody gets anything by default
REVOKE ALL ON SCHEMA staging, dw FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA staging, dw FROM PUBLIC;

-- ETL loader: full rights on both schemas
GRANT USAGE, CREATE ON SCHEMA staging, dw TO etl_loader;
GRANT ALL ON ALL TABLES    IN SCHEMA staging, dw TO etl_loader;
GRANT ALL ON ALL SEQUENCES IN SCHEMA staging, dw TO etl_loader;

-- Analysts: read dw only, never staging (raw, uncleaned data)
GRANT USAGE ON SCHEMA dw TO analyst_reader;
GRANT SELECT ON dw.dim_date, dw.dim_store, dw.dim_product,
                dw.fact_sales, dw.fact_inventory_snapshot TO analyst_reader;

-- Customer names are personal information: analysts get a view without them
CREATE OR REPLACE VIEW dw.v_customer_analytics AS
SELECT customer_key, customer_id, city, loyalty_tier, joined_date, tenure_days, tenure_band
FROM dw.dim_customer;
GRANT SELECT ON dw.v_customer_analytics TO analyst_reader;
-- (no SELECT on dw.dim_customer itself for analyst_reader)
