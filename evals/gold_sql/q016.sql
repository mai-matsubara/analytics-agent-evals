-- Net revenue by customer region, October 2026.
SELECT
    c.region,
    SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS net_revenue
FROM order_items AS oi
JOIN orders AS o ON o.order_id = oi.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
GROUP BY c.region;
