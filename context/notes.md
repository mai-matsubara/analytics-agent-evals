Standard row exclusions (the governed definition of every order- and return-based metric; apply them unless the question explicitly asks to include these rows):
- Test accounts: exclude orders whose customer has customers.is_test = TRUE. This applies to revenue, AOV, order counts, distinct-customer counts, attributed orders/revenue (ROAS, cost per order, attribution share), return rates and refund totals. Reach returns through order_items -> orders -> customers to apply it.
- Cancelled orders: exclude orders.status = 'cancelled' from revenue, AOV, order and customer counts, attributed orders/revenue, and return-rate denominators.
- Rejected returns: exclude returns.status = 'rejected' when counting returned units or returned orders (return rates).
- Net revenue = SUM(quantity * unit_price - discount_amount) over order_items of the included orders. It is net of discounts only. Do not subtract refunds; refunds are a separate metric (SUM(refund_amount)).
- These exclusions do not apply to marketing_spend_daily, campaigns or inventory tables, which have no customer rows.

Return maturity (when to choose decline_immature):
- "Data complete through as_of" does not make every metric final. Returns arrive up to 30 days after an order, so a return metric tied to an order cohort (unit or order return rate, returned units, refunds or returns "for orders placed in" a window) is not final until every order in the cohort is at least 30 days old.
- With as_of = 2026-11-30, such a cohort is final only if its last order_date is on or before 2026-10-31; otherwise choose decline_immature. Do not compute a partial rate or answer with a caveat.
- This does not apply to revenue, AOV, order or customer counts, marketing or inventory metrics (final through as_of), nor to refunds or returns counted by return_date (returns made or refunds paid in a period), which are final through as_of.
- A period after as_of is decline_out_of_range, not decline_immature.
