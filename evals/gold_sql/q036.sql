-- Marketing spend by marketing channel, Q3 2026.
SELECT cp.channel, SUM(s.spend_usd) AS spend_usd
FROM marketing_spend_daily AS s
JOIN campaigns AS cp ON cp.campaign_id = s.campaign_id
WHERE s.spend_date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
GROUP BY cp.channel;
