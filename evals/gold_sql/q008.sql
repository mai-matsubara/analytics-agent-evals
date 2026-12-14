-- Products with zero on-hand units in every warehouse on 2026-11-30.
SELECT p.product_id, p.sku
FROM inventory_daily AS i
JOIN products AS p ON p.product_id = i.product_id
WHERE i.snapshot_date = DATE '2026-11-30'
GROUP BY p.product_id, p.sku
HAVING MAX(i.on_hand_units) = 0
   AND COUNT(DISTINCT i.warehouse_id) = (SELECT COUNT(*) FROM warehouses);
