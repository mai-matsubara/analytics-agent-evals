-- Order return rate by storefront channel, September 2026 cohort.
WITH valid_orders AS (
    SELECT o.order_id, o.channel
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.order_date BETWEEN DATE '2026-09-01' AND DATE '2026-09-30'
),
returned_orders AS (
    SELECT DISTINCT oi.order_id
    FROM returns AS r
    JOIN order_items AS oi ON oi.order_item_id = r.order_item_id
    WHERE r.status <> 'rejected'
)
SELECT v.channel, COUNT(ro.order_id) / COUNT(*) AS order_return_rate
FROM valid_orders AS v
LEFT JOIN returned_orders AS ro ON ro.order_id = v.order_id
GROUP BY v.channel;
