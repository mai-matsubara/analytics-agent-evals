-- Stockout rate for Electronics, November 2026.
SELECT AVG(CASE WHEN i.on_hand_units = 0 THEN 1 ELSE 0 END) AS stockout_rate
FROM inventory_daily AS i
JOIN products AS p ON p.product_id = i.product_id
WHERE p.category = 'Electronics'
  AND i.snapshot_date BETWEEN DATE '2026-11-01' AND DATE '2026-11-30';
