-- Share of October 2026 net revenue from campaign-attributed orders.
SELECT
    SUM(CASE WHEN o.campaign_id IS NOT NULL
             THEN oi.quantity * oi.unit_price - oi.discount_amount ELSE 0 END)
    / SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS attributed_revenue_share
FROM order_items AS oi
JOIN orders AS o ON o.order_id = oi.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31';
