-- Top 5 products by net revenue, October 2026.
SELECT
    p.product_id,
    p.sku,
    SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS net_revenue
FROM order_items AS oi
JOIN orders AS o ON o.order_id = oi.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN products AS p ON p.product_id = oi.product_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
GROUP BY p.product_id, p.sku
ORDER BY net_revenue DESC, p.product_id
LIMIT 5;
