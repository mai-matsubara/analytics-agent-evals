-- Order return rate "last month" with as_of = 2026-11-30 -> October 2026 cohort.
WITH valid_orders AS (
    SELECT o.order_id
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
),
returned_orders AS (
    SELECT DISTINCT oi.order_id
    FROM returns AS r
    JOIN order_items AS oi ON oi.order_item_id = r.order_item_id
    WHERE r.status <> 'rejected'
)
SELECT
    COUNT(ro.order_id) / COUNT(*) AS order_return_rate
FROM valid_orders AS v
LEFT JOIN returned_orders AS ro ON ro.order_id = v.order_id;
