-- Category with the largest increase in unit return rate, Sep -> Oct 2026 cohorts.
WITH lines AS (
    SELECT oi.order_item_id, oi.quantity, p.category,
           date_trunc('month', o.order_date) AS cohort_month
    FROM order_items AS oi
    JOIN orders AS o ON o.order_id = oi.order_id
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN products AS p ON p.product_id = oi.product_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.order_date BETWEEN DATE '2026-09-01' AND DATE '2026-10-31'
),
valid_returns AS (
    SELECT order_item_id, SUM(quantity) AS returned_units
    FROM returns
    WHERE status <> 'rejected'
    GROUP BY order_item_id
),
rates AS (
    SELECT
        l.category,
        SUM(COALESCE(r.returned_units, 0)) FILTER (WHERE l.cohort_month = DATE '2026-09-01')
            / SUM(l.quantity) FILTER (WHERE l.cohort_month = DATE '2026-09-01') AS sep_rate,
        SUM(COALESCE(r.returned_units, 0)) FILTER (WHERE l.cohort_month = DATE '2026-10-01')
            / SUM(l.quantity) FILTER (WHERE l.cohort_month = DATE '2026-10-01') AS oct_rate
    FROM lines AS l
    LEFT JOIN valid_returns AS r ON r.order_item_id = l.order_item_id
    GROUP BY l.category
)
SELECT category, oct_rate - sep_rate AS rate_increase
FROM rates
ORDER BY rate_increase DESC
LIMIT 1;
