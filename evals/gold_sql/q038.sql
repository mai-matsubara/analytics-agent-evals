-- Campaign with the highest ROAS, October 2026.
WITH revenue AS (
    SELECT o.campaign_id, SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS revenue
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN order_items AS oi ON oi.order_id = o.order_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.campaign_id IS NOT NULL
      AND o.order_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
    GROUP BY o.campaign_id
),
spend AS (
    SELECT campaign_id, SUM(spend_usd) AS spend_usd
    FROM marketing_spend_daily
    WHERE spend_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
    GROUP BY campaign_id
)
SELECT cp.campaign_name, COALESCE(r.revenue, 0) / s.spend_usd AS roas
FROM spend AS s
JOIN campaigns AS cp ON cp.campaign_id = s.campaign_id
LEFT JOIN revenue AS r ON r.campaign_id = s.campaign_id
ORDER BY roas DESC, cp.campaign_name
LIMIT 1;
