-- AOV by storefront channel, last 7 days ending as_of (2026-11-24 .. 2026-11-30).
WITH order_totals AS (
    SELECT o.order_id, o.channel,
           SUM(oi.quantity * oi.unit_price - oi.discount_amount) AS order_net
    FROM orders AS o
    JOIN customers AS c ON c.customer_id = o.customer_id
    JOIN order_items AS oi ON oi.order_id = o.order_id
    WHERE NOT c.is_test
      AND o.status <> 'cancelled'
      AND o.order_date BETWEEN DATE '2026-11-24' AND DATE '2026-11-30'
    GROUP BY o.order_id, o.channel
)
SELECT channel, SUM(order_net) / COUNT(*) AS aov
FROM order_totals
GROUP BY channel;
