-- Spend per attributed order by marketing channel, October 2026.
WITH attributed AS (
    SELECT cp.channel, COUNT(*) AS orders
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN campaigns AS cp ON cp.campaign_id = o.campaign_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
    GROUP BY cp.channel
),
spend AS (
    SELECT cp.channel, SUM(s.spend_usd) AS spend_usd
    FROM marketing_spend_daily AS s
    JOIN campaigns AS cp ON cp.campaign_id = s.campaign_id
    WHERE s.spend_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
    GROUP BY cp.channel
)
SELECT s.channel, s.spend_usd / a.orders AS cost_per_order
FROM spend AS s
JOIN attributed AS a ON a.channel = s.channel;
