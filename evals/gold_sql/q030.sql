-- Stockout rate by product category on 2026-11-30.
SELECT
    p.category,
    AVG(CASE WHEN i.on_hand_units = 0 THEN 1 ELSE 0 END) AS stockout_rate
FROM inventory_daily AS i
JOIN products AS p ON p.product_id = i.product_id
WHERE i.snapshot_date = DATE '2026-11-30'
GROUP BY p.category;
