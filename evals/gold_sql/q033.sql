-- Products with inbound units pending at the NA warehouse on 2026-11-30.
SELECT COUNT(DISTINCT i.product_id) AS products_with_inbound
FROM inventory_daily AS i
JOIN warehouses AS w ON w.warehouse_id = i.warehouse_id
WHERE w.region = 'NA'
  AND i.snapshot_date = DATE '2026-11-30'
  AND i.inbound_units > 0;
