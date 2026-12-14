-- Refund amount "last month" = returns made in October 2026.
SELECT SUM(r.refund_amount) AS refund_amount
FROM returns AS r
JOIN order_items AS oi ON oi.order_item_id = r.order_item_id
JOIN orders AS o ON o.order_id = oi.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND r.status = 'refunded'
  AND r.return_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31';
