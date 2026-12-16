Standard row exclusions (the governed definition of every order- and return-based metric; apply them unless the question explicitly asks to include these rows):
- Test accounts: exclude orders whose customer has customers.is_test = TRUE. This applies to revenue, AOV, order counts, distinct-customer counts, attributed orders/revenue (ROAS, cost per order, attribution share), return rates and refund totals. Reach returns through order_items -> orders -> customers to apply it.
- Cancelled orders: exclude orders.status = 'cancelled' from revenue, AOV, order and customer counts, attributed orders/revenue, and return-rate denominators.
- Rejected returns: exclude returns.status = 'rejected' when counting returned units or returned orders (return rates).
- Net revenue = SUM(quantity * unit_price - discount_amount) over order_items of the included orders. It is net of discounts only. Do not subtract refunds; refunds are a separate metric (SUM(refund_amount)).
- These exclusions do not apply to marketing_spend_daily, campaigns or inventory tables, which have no customer rows.

Relative time (as_of = 2026-11-30 is "today"):
- The calendar month and quarter that contain as_of are the current period ("this month", "this quarter"), even though as_of is their last day.
- "Last month" / "last quarter" / "last year" = the complete calendar period immediately before the current one, never the period containing as_of.
- "Last N days" / "past N days" = the N days ending on as_of, inclusive.
