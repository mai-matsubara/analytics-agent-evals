-- AOV in October 2026 for customers who signed up in 2026.
WITH order_totals AS (
    SELECT o.order_id, SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS order_net
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN order_items AS oi ON oi.order_id = o.order_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND c.signup_date BETWEEN DATE '2026-01-01' AND DATE '2026-12-31'
      AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
    GROUP BY o.order_id
)
SELECT SUM(order_net) / COUNT(*) AS aov
FROM order_totals;
