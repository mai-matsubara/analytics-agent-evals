-- Unit return rate by category, October 2026 order cohort.
WITH lines AS (
    SELECT oi.order_item_id, oi.quantity, p.category
    FROM order_items AS oi
    JOIN orders AS o ON o.order_id = oi.order_id
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN products AS p ON p.product_id = oi.product_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
),
valid_returns AS (
    SELECT order_item_id, SUM(quantity) AS returned_units
    FROM returns
    WHERE status <> 'rejected'
    GROUP BY order_item_id
)
SELECT
    l.category,
    SUM(COALESCE(r.returned_units, 0)) / SUM(l.quantity) AS unit_return_rate
FROM lines AS l
LEFT JOIN valid_returns AS r ON r.order_item_id = l.order_item_id
GROUP BY l.category;
