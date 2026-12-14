-- Order count, Q3 2026.
SELECT COUNT(*) AS order_count
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30';
