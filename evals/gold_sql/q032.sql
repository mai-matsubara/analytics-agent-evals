-- Total on-hand units by warehouse region, 2026-11-30.
SELECT w.region, SUM(i.on_hand_units) AS on_hand_units
FROM inventory_daily AS i
JOIN warehouses AS w ON w.warehouse_id = i.warehouse_id
WHERE i.snapshot_date = DATE '2026-11-30'
GROUP BY w.region;
