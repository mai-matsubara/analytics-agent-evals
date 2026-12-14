-- Warehouse with the most out-of-stock product-days, October 2026.
SELECT w.warehouse_code, COUNT(*) AS stockout_product_days
FROM inventory_daily AS i
JOIN warehouses AS w ON w.warehouse_id = i.warehouse_id
WHERE i.on_hand_units = 0
  AND i.snapshot_date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
GROUP BY w.warehouse_code
ORDER BY stockout_product_days DESC, w.warehouse_code
LIMIT 1;
