-- Stockout rate by warehouse region, November 2026.
SELECT
    w.region,
    AVG(CASE WHEN i.on_hand_units = 0 THEN 1 ELSE 0 END) AS stockout_rate
FROM inventory_daily AS i
JOIN warehouses AS w ON w.warehouse_id = i.warehouse_id
WHERE i.snapshot_date BETWEEN DATE '2026-11-01' AND DATE '2026-11-30'
GROUP BY w.region;
