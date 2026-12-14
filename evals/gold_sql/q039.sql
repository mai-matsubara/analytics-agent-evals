-- Campaign-attributed orders by marketing channel, October 2026.
SELECT cp.channel, COUNT(*) AS attributed_orders
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
JOIN campaigns AS cp ON cp.campaign_id = o.campaign_id
WHERE NOT c.is_test
  AND o.status <> 'cancelled'
  AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
GROUP BY cp.channel;
