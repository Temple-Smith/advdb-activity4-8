-- =====================================================================
-- Analytical queries against the dw star schema.
-- Each query starts with "-- name: <id>"; dashboards/build_dashboards.py
-- runs them by name, so the charts and this file can never disagree.
-- Net sales = sales_amount including returns (returns are negative).
-- =====================================================================

-- name: kpis
SELECT ROUND(SUM(f.sales_amount), 2)                                  AS net_sales,
       ROUND(SUM(f.gross_margin), 2)                                  AS gross_margin,
       ROUND(SUM(f.gross_margin) / NULLIF(SUM(f.sales_amount), 0) * 100, 1) AS margin_pct,
       COUNT(DISTINCT f.receipt_no)                                   AS receipts,
       ROUND(SUM(f.sales_amount) / COUNT(DISTINCT f.receipt_no), 2)   AS avg_basket,
       ROUND(AVG(f.is_return::int) * 100, 1)                          AS return_line_pct
FROM dw.fact_sales f;

-- name: weekly_sales_by_region
SELECT d.week_start, s.region, ROUND(SUM(f.sales_amount), 2) AS net_sales
FROM dw.fact_sales f
JOIN dw.dim_date  d ON d.date_key  = f.date_key
JOIN dw.dim_store s ON s.store_key = f.store_key
GROUP BY d.week_start, s.region
ORDER BY d.week_start, s.region;

-- name: sales_by_region
SELECT s.region, s.store_name,
       ROUND(SUM(f.sales_amount), 2) AS net_sales,
       ROUND(SUM(f.gross_margin), 2) AS gross_margin,
       COUNT(DISTINCT f.receipt_no)  AS receipts
FROM dw.fact_sales f
JOIN dw.dim_store s ON s.store_key = f.store_key
GROUP BY s.region, s.store_name
ORDER BY net_sales DESC;

-- name: sales_by_category
SELECT p.category,
       ROUND(SUM(f.sales_amount), 2) AS net_sales,
       ROUND(SUM(f.gross_margin), 2) AS gross_margin,
       SUM(f.quantity)               AS net_units
FROM dw.fact_sales f
JOIN dw.dim_product p ON p.product_key = f.product_key
GROUP BY p.category
ORDER BY net_sales DESC;

-- name: top_products
SELECT p.product_name, p.category, ROUND(SUM(f.sales_amount), 2) AS net_sales
FROM dw.fact_sales f
JOIN dw.dim_product p ON p.product_key = f.product_key
GROUP BY p.product_name, p.category
ORDER BY net_sales DESC
LIMIT 10;

-- name: sales_by_weekday
SELECT d.day_of_week, d.day_name, ROUND(SUM(f.sales_amount), 2) AS net_sales
FROM dw.fact_sales f
JOIN dw.dim_date d ON d.date_key = f.date_key
GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week;

-- name: inventory_turnover_by_category
-- Turnover over the 12-week period = units sold / average units on hand.
WITH sold AS (
    SELECT p.category, SUM(f.quantity) AS units_sold
    FROM dw.fact_sales f JOIN dw.dim_product p ON p.product_key = f.product_key
    GROUP BY p.category),
stock AS (
    SELECT p.category,
           AVG(i.on_hand)                                     AS avg_on_hand_per_sku_store,
           SUM(i.on_hand)::numeric / COUNT(DISTINCT i.date_key) AS avg_on_hand_total,
           SUM(i.restock_event::int)                          AS restock_events,
           ROUND(AVG(i.below_reorder::int) * 100, 1)          AS pct_below_reorder,
           SUM(i.is_stockout::int)                            AS stockouts
    FROM dw.fact_inventory_snapshot i JOIN dw.dim_product p ON p.product_key = i.product_key
    GROUP BY p.category)
SELECT st.category, so.units_sold,
       ROUND(st.avg_on_hand_total, 1)                   AS avg_units_on_hand,
       ROUND(so.units_sold / st.avg_on_hand_total, 2)   AS turnover,
       st.restock_events, st.pct_below_reorder, st.stockouts
FROM stock st JOIN sold so USING (category)
ORDER BY turnover DESC;

-- name: restock_by_store
SELECT s.store_name, s.region,
       SUM(i.restock_event::int)                  AS restock_events,
       SUM(i.units_restocked)                     AS units_restocked,
       ROUND(AVG(i.below_reorder::int) * 100, 1)  AS pct_below_reorder,
       SUM(i.is_stockout::int)                    AS stockouts
FROM dw.fact_inventory_snapshot i
JOIN dw.dim_store s ON s.store_key = i.store_key
GROUP BY s.store_name, s.region
ORDER BY s.store_name;

-- name: below_reorder_weekly
-- Products below reorder point with NO restock that week = unaddressed shortfall
SELECT d.full_date AS week_start,
       SUM(i.below_reorder::int)                                AS below_reorder,
       SUM((i.below_reorder AND NOT i.restock_event)::int)      AS below_reorder_not_restocked
FROM dw.fact_inventory_snapshot i
JOIN dw.dim_date d ON d.date_key = i.date_key
GROUP BY d.full_date
ORDER BY d.full_date;

-- name: tier_segments
SELECT c.loyalty_tier,
       COUNT(DISTINCT c.customer_key)                                         AS customers,
       ROUND(SUM(f.sales_amount), 2)                                          AS net_sales,
       ROUND(SUM(f.sales_amount) / COUNT(DISTINCT c.customer_key), 2)         AS sales_per_customer,
       ROUND(COUNT(DISTINCT f.receipt_no)::numeric / COUNT(DISTINCT c.customer_key), 2) AS visits_per_customer
FROM dw.dim_customer c
JOIN dw.fact_sales f ON f.customer_key = c.customer_key
GROUP BY c.loyalty_tier
ORDER BY CASE c.loyalty_tier WHEN 'Gold' THEN 1 WHEN 'Silver' THEN 2 WHEN 'Bronze' THEN 3 ELSE 4 END;

-- name: visit_frequency
-- How many customers came back: distribution of receipts (visits) per customer
WITH v AS (SELECT customer_key, COUNT(DISTINCT receipt_no) AS visits FROM dw.fact_sales GROUP BY customer_key)
SELECT CASE WHEN visits >= 7 THEN '7+' ELSE visits::text END AS visits, COUNT(*) AS customers
FROM v GROUP BY 1
ORDER BY MIN(visits);

-- name: retention_by_tier
-- Customers who bought in weeks 1-6, and the share of them who bought again in weeks 7-12
WITH first_half AS (
    SELECT DISTINCT f.customer_key FROM dw.fact_sales f JOIN dw.dim_date d ON d.date_key = f.date_key
    WHERE d.week_of_period <= 6),
second_half AS (
    SELECT DISTINCT f.customer_key FROM dw.fact_sales f JOIN dw.dim_date d ON d.date_key = f.date_key
    WHERE d.week_of_period >= 7)
SELECT c.loyalty_tier,
       COUNT(*)                                                     AS active_weeks_1_6,
       COUNT(sh.customer_key)                                       AS retained_weeks_7_12,
       ROUND(COUNT(sh.customer_key)::numeric / COUNT(*) * 100, 1)   AS retention_pct
FROM first_half fh
JOIN dw.dim_customer c ON c.customer_key = fh.customer_key
LEFT JOIN second_half sh ON sh.customer_key = fh.customer_key
GROUP BY c.loyalty_tier
ORDER BY CASE c.loyalty_tier WHEN 'Gold' THEN 1 WHEN 'Silver' THEN 2 WHEN 'Bronze' THEN 3 ELSE 4 END;

-- name: sales_by_city
SELECT c.city, COUNT(DISTINCT c.customer_key) AS customers, ROUND(SUM(f.sales_amount), 2) AS net_sales
FROM dw.fact_sales f
JOIN dw.dim_customer c ON c.customer_key = f.customer_key
GROUP BY c.city
ORDER BY net_sales DESC;
