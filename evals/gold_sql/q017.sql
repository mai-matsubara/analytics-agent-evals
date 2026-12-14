-- Share of October 2026 orders placed through the app storefront.
SELECT AVG(CASE WHEN o.channel = 'app' THEN 1 ELSE 0 END) AS app_order_share
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31';
