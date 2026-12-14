-- Cancellation rate, October 2026: cancelled orders stay in the denominator.
SELECT AVG(CASE WHEN o.status = 'cancelled' THEN 1 ELSE 0 END) AS cancellation_rate
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31';
