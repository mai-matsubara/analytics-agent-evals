-- Click-through rate by marketing channel, October 2026 (ratio of sums).
SELECT cp.channel, SUM(s.clicks) / SUM(s.impressions) AS ctr
FROM marketing_spend_daily AS s
JOIN campaigns AS cp ON cp.campaign_id = s.campaign_id
WHERE s.spend_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
GROUP BY cp.channel;
