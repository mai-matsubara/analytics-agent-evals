-- Top 5 return reasons by returned units, Q3 2026 (return-date window).
SELECT
    r.reason_code,
    SUM(r.quantity) AS returned_units
FROM returns AS r
JOIN order_items AS oi ON oi.order_item_id = r.order_item_id
JOIN orders AS o ON o.order_id = oi.order_id
JOIN customers AS c ON c.customer_id = o.customer_id
WHERE NOT c.is_test
  AND r.status <> 'rejected'
  AND r.return_date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
GROUP BY r.reason_code
ORDER BY returned_units DESC, r.reason_code
LIMIT 5;
