-- ROAS by marketing channel, October 2026 (order_date and spend_date in the same window).
WITH attributed_revenue AS (
    SELECT cp.channel,
           SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS revenue
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN order_items AS oi ON oi.order_id = o.order_id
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
SELECT s.channel, COALESCE(a.revenue, 0) / s.spend_usd AS roas
FROM spend AS s
LEFT JOIN attributed_revenue AS a ON a.channel = s.channel;
