-- Distinct ordering customers, October 2026.
SELECT COUNT(DISTINCT o.customer_id) AS customers
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31';
