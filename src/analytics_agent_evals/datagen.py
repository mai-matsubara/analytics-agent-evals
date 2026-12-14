"""Deterministic synthetic e-commerce warehouse.

Three domains, nine tables:

- sales & returns: customers, products, orders, order_items, returns
- inventory: warehouses, inventory_daily
- marketing: campaigns, marketing_spend_daily

Everything is derived from a single numpy ``Generator`` seeded once, so the same
seed always yields the same rows. The data deliberately contains traps that a
careless analytics agent will fall into (test customers, cancelled orders,
partial and rejected returns, immature return cohorts, stockouts, a planted
return-rate spike). See ``context/metrics.yaml`` for how each trap is handled.
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

START_DATE = dt.date(2026, 1, 1)
AS_OF = dt.date(2026, 11, 30)
DEFAULT_SEED = 7

N_CUSTOMERS = 5_000
N_PRODUCTS = 400
TEST_CUSTOMER_SHARE = 0.01
BASE_ORDERS_PER_DAY = 85

CATEGORIES = ["Apparel", "Beauty", "Electronics", "Home", "Sports", "Toys"]
CATEGORY_WEIGHTS = [0.26, 0.14, 0.16, 0.18, 0.14, 0.12]
# (median unit price, lognormal sigma)
CATEGORY_PRICE = {
    "Apparel": (38.0, 0.45),
    "Beauty": (22.0, 0.40),
    "Electronics": (140.0, 0.70),
    "Home": (55.0, 0.60),
    "Sports": (60.0, 0.55),
    "Toys": (30.0, 0.50),
}
# Probability that an order line gets a return request.
CATEGORY_RETURN_PROB = {
    "Apparel": 0.18,
    "Beauty": 0.04,
    "Electronics": 0.08,
    "Home": 0.06,
    "Sports": 0.07,
    "Toys": 0.05,
}
# Planted signal: Apparel lines ordered in October 2026 are returned far more often.
PLANTED_SPIKE = {"category": "Apparel", "month": 10, "return_prob": 0.30}

REASON_CODES = [
    "size_fit",
    "defective",
    "not_as_described",
    "changed_mind",
    "damaged_in_transit",
    "arrived_late",
]
REASON_WEIGHTS_DEFAULT = [0.05, 0.25, 0.20, 0.25, 0.15, 0.10]
REASON_WEIGHTS_APPAREL = [0.50, 0.05, 0.15, 0.20, 0.05, 0.05]

REGIONS = ["NA", "EU", "APAC"]
REGION_WEIGHTS = [0.5, 0.3, 0.2]
ORDER_CHANNELS = ["web", "app", "marketplace"]
ORDER_CHANNEL_WEIGHTS = [0.50, 0.35, 0.15]
MARKETING_CHANNELS = ["search", "social", "email", "affiliate"]
# median daily spend per campaign, USD
MARKETING_DAILY_SPEND = {"search": 900.0, "social": 650.0, "email": 120.0, "affiliate": 300.0}
CAMPAIGN_ATTRIBUTION_PROB = 0.30

# Products forced out of stock in every warehouse at the end of the window.
N_PLANTED_FULL_STOCKOUTS = 4
PLANTED_STOCKOUT_START = dt.date(2026, 11, 24)

TABLES = [
    "customers",
    "products",
    "orders",
    "order_items",
    "returns",
    "warehouses",
    "inventory_daily",
    "campaigns",
    "marketing_spend_daily",
]


_DAY = np.timedelta64(1, "D")


def _days(start: dt.date, end: dt.date) -> np.ndarray:
    """Inclusive day range as datetime64[D]."""
    return np.arange(np.datetime64(start), np.datetime64(end) + _DAY, dtype="datetime64[D]")


def _cents(x: np.ndarray) -> np.ndarray:
    return np.round(x.astype(np.float64), 2)


def _customers(rng: np.random.Generator) -> dict[str, np.ndarray]:
    ids = np.arange(1, N_CUSTOMERS + 1, dtype=np.int64)
    signup_span = (np.datetime64(AS_OF) - np.datetime64("2024-01-01")).astype(int)
    offsets = rng.integers(0, signup_span + 1, N_CUSTOMERS).astype("timedelta64[D]")
    signup = np.datetime64("2024-01-01") + offsets
    region = rng.choice(REGIONS, N_CUSTOMERS, p=REGION_WEIGHTS)
    is_test = rng.random(N_CUSTOMERS) < TEST_CUSTOMER_SHARE
    return {
        "customer_id": ids,
        "signup_date": signup.astype("datetime64[D]"),
        "region": region,
        "is_test": is_test,
    }


def _products(rng: np.random.Generator) -> dict[str, np.ndarray]:
    ids = np.arange(1, N_PRODUCTS + 1, dtype=np.int64)
    category = rng.choice(CATEGORIES, N_PRODUCTS, p=CATEGORY_WEIGHTS)
    price = np.empty(N_PRODUCTS)
    for cat, (median, sigma) in CATEGORY_PRICE.items():
        mask = category == cat
        price[mask] = median * rng.lognormal(0.0, sigma, mask.sum())
    sku = np.array([f"{c[:3].upper()}-{i:04d}" for c, i in zip(category, ids)])
    return {
        "product_id": ids,
        "sku": sku,
        "category": category,
        "unit_price": _cents(np.maximum(price, 3.0)),
    }


def _campaigns(rng: np.random.Generator) -> dict[str, np.ndarray]:
    # Three flights per marketing channel; the last flight covers Sep-Nov so every
    # channel is live in October.
    flights = [("2026-01-05", "2026-04-30"), ("2026-05-01", "2026-08-31"), ("2026-09-01", AS_OF)]
    rows = []
    cid = 1
    for start, end in flights:
        for ch in MARKETING_CHANNELS:
            jitter = int(rng.integers(0, 10))
            s = np.datetime64(start) + np.timedelta64(jitter, "D")
            rows.append((cid, ch, f"{ch}-{str(s)[:7]}", s, np.datetime64(end)))
            cid += 1
    return {
        "campaign_id": np.array([r[0] for r in rows], dtype=np.int64),
        "channel": np.array([r[1] for r in rows]),
        "campaign_name": np.array([r[2] for r in rows]),
        "start_date": np.array([r[3] for r in rows], dtype="datetime64[D]"),
        "end_date": np.array([r[4] for r in rows], dtype="datetime64[D]"),
    }


def _spend(rng: np.random.Generator, campaigns: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    dates, cids, spend, impressions, clicks = [], [], [], [], []
    for cid, ch, s, e in zip(
        campaigns["campaign_id"],
        campaigns["channel"],
        campaigns["start_date"],
        campaigns["end_date"],
    ):
        days = np.arange(s, e + _DAY, dtype="datetime64[D]")
        n = len(days)
        sp = MARKETING_DAILY_SPEND[ch] * rng.lognormal(0.0, 0.25, n)
        imp = np.round(sp * rng.uniform(80, 140, n)).astype(np.int64)
        clk = np.round(imp * rng.uniform(0.005, 0.03, n)).astype(np.int64)
        dates.append(days)
        cids.append(np.full(n, cid, dtype=np.int64))
        spend.append(sp)
        impressions.append(imp)
        clicks.append(clk)
    return {
        "spend_date": np.concatenate(dates),
        "campaign_id": np.concatenate(cids),
        "spend_usd": _cents(np.concatenate(spend)),
        "impressions": np.concatenate(impressions),
        "clicks": np.concatenate(clicks),
    }


def _orders(
    rng: np.random.Generator,
    customers: dict[str, np.ndarray],
    campaigns: dict[str, np.ndarray],
) -> dict[str, np.ndarray]:
    days = _days(START_DATE, AS_OF)
    dow = (days.astype(np.int64) + 3) % 7  # 0 = Monday
    weekly = np.where(dow >= 5, 1.15, 1.0)
    month = days.astype("datetime64[M]").astype(int) % 12 + 1
    seasonal = np.where(month == 11, 1.35, 1.0) * (1.0 + 0.015 * (month - 1))
    counts = rng.poisson(BASE_ORDERS_PER_DAY * weekly * seasonal)
    order_date = np.repeat(days, counts)
    n = len(order_date)

    seconds = rng.integers(0, 86_400, n)
    ordered_at = order_date.astype("datetime64[s]") + seconds

    # Test accounts place orders far more often than real customers.
    w = np.where(customers["is_test"], 8.0, 1.0)
    customer_id = rng.choice(customers["customer_id"], n, p=w / w.sum())

    age = (np.datetime64(AS_OF) - order_date).astype(int)
    status = np.where(age <= 1, "placed", np.where(age <= 5, "shipped", "delivered")).astype(object)
    status[rng.random(n) < 0.04] = "cancelled"

    channel = rng.choice(ORDER_CHANNELS, n, p=ORDER_CHANNEL_WEIGHTS)

    campaign_id = np.full(n, -1, dtype=np.int64)
    attributed = rng.random(n) < CAMPAIGN_ATTRIBUTION_PROB
    pick = rng.random(n)
    for i in np.flatnonzero(attributed):
        d = order_date[i]
        live = campaigns["campaign_id"][
            (campaigns["start_date"] <= d) & (campaigns["end_date"] >= d)
        ]
        if len(live):
            campaign_id[i] = live[int(pick[i] * len(live))]

    order_id = np.arange(100_001, 100_001 + n, dtype=np.int64)
    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "ordered_at": ordered_at,
        "order_date": order_date,
        "status": status.astype(str),
        "channel": channel,
        "campaign_id": campaign_id,  # -1 -> NULL when written
    }


def _order_items(
    rng: np.random.Generator, orders: dict[str, np.ndarray], products: dict[str, np.ndarray]
) -> dict[str, np.ndarray]:
    n_orders = len(orders["order_id"])
    lines_per_order = rng.choice([1, 2, 3], n_orders, p=[0.6, 0.3, 0.1])
    order_id = np.repeat(orders["order_id"], lines_per_order)
    n = len(order_id)
    popularity = 1.0 / np.arange(1, N_PRODUCTS + 1) ** 0.6
    popularity = rng.permutation(popularity)
    product_idx = rng.choice(N_PRODUCTS, n, p=popularity / popularity.sum())
    quantity = rng.choice([1, 2, 3], n, p=[0.7, 0.2, 0.1]).astype(np.int64)
    unit_price = products["unit_price"][product_idx]
    gross = quantity * unit_price
    discounted = rng.random(n) < 0.2
    discount = np.where(discounted, gross * rng.uniform(0.05, 0.25, n), 0.0)
    return {
        "order_item_id": np.arange(1, n + 1, dtype=np.int64),
        "order_id": order_id,
        "product_id": products["product_id"][product_idx],
        "quantity": quantity,
        "unit_price": unit_price,
        "discount_amount": _cents(discount),
    }


def _returns(
    rng: np.random.Generator,
    orders: dict[str, np.ndarray],
    items: dict[str, np.ndarray],
    products: dict[str, np.ndarray],
) -> dict[str, np.ndarray]:
    order_pos = items["order_id"] - orders["order_id"][0]
    order_date = orders["order_date"][order_pos]
    ordered_at = orders["ordered_at"][order_pos]
    order_status = orders["status"][order_pos]
    category = products["category"][items["product_id"] - 1]
    month = order_date.astype("datetime64[M]").astype(int) % 12 + 1

    prob = np.array([CATEGORY_RETURN_PROB[c] for c in category])
    spike = (category == PLANTED_SPIKE["category"]) & (month == PLANTED_SPIKE["month"])
    prob = np.where(spike, PLANTED_SPIKE["return_prob"], prob)

    n = len(items["order_item_id"])
    draw = rng.random(n)
    lag_days = 1.0 + rng.exponential(8.0, n)
    lag_seconds = np.round(lag_days * 86_400).astype(np.int64)
    returned_at = ordered_at + lag_seconds.astype("timedelta64[s]")
    return_date = returned_at.astype("datetime64[D]")

    # Cancelled orders are never returned; returns that would land after AS_OF
    # have not happened yet (this is what makes recent cohorts immature).
    chosen = (draw < prob) & (order_status != "cancelled") & (return_date <= np.datetime64(AS_OF))
    idx = np.flatnonzero(chosen)
    m = len(idx)

    qty_sold = items["quantity"][idx]
    partial = (qty_sold > 1) & (rng.random(m) < 0.4)
    qty_returned = np.where(partial, rng.integers(1, np.maximum(qty_sold, 2)), qty_sold)

    reasons = np.empty(m, dtype=object)
    is_apparel = category[idx] == "Apparel"
    reasons[is_apparel] = rng.choice(REASON_CODES, is_apparel.sum(), p=REASON_WEIGHTS_APPAREL)
    reasons[~is_apparel] = rng.choice(REASON_CODES, (~is_apparel).sum(), p=REASON_WEIGHTS_DEFAULT)

    r_date = return_date[idx]
    settled = r_date <= np.datetime64(AS_OF) - np.timedelta64(5, "D")
    status = np.where(settled, "refunded", np.where(rng.random(m) < 0.5, "requested", "received"))
    status = status.astype(object)
    status[rng.random(m) < 0.08] = "rejected"
    status = status.astype(str)

    line_net = items["quantity"][idx] * items["unit_price"][idx] - items["discount_amount"][idx]
    refund = np.where(status == "refunded", line_net * qty_returned / qty_sold, np.nan)

    return {
        "return_id": np.arange(500_001, 500_001 + m, dtype=np.int64),
        "order_item_id": items["order_item_id"][idx],
        "returned_at": returned_at[idx],
        "return_date": r_date,
        "quantity": qty_returned.astype(np.int64),
        "reason_code": reasons.astype(str),
        "refund_amount": _cents(refund),  # NaN -> NULL when written
        "status": status,
    }


def _warehouses() -> dict[str, np.ndarray]:
    return {
        "warehouse_id": np.array([1, 2, 3], dtype=np.int64),
        "warehouse_code": np.array(["WH-NA1", "WH-EU1", "WH-AP1"]),
        "region": np.array(REGIONS),
    }


def _inventory(
    rng: np.random.Generator,
    products: dict[str, np.ndarray],
    warehouses: dict[str, np.ndarray],
) -> dict[str, np.ndarray]:
    days = _days(START_DATE, AS_OF)
    n_wh = len(warehouses["warehouse_id"])
    pairs = N_PRODUCTS * n_wh
    product_id = np.repeat(products["product_id"], n_wh)
    warehouse_id = np.tile(warehouses["warehouse_id"], N_PRODUCTS)

    demand_rate = rng.uniform(0.3, 4.0, pairs)
    reorder_point = np.ceil(demand_rate * rng.uniform(3, 8, pairs))
    reorder_qty = np.ceil(demand_rate * rng.uniform(15, 35, pairs))
    lead_time = rng.integers(4, 15, pairs)

    on_hand = np.ceil(demand_rate * rng.uniform(10, 40, pairs))
    pending_qty = np.zeros(pairs)
    arrive_in = np.full(pairs, -1)

    planted = rng.choice(products["product_id"], N_PLANTED_FULL_STOCKOUTS, replace=False)
    planted_mask = np.isin(product_id, planted)
    planted_from = np.datetime64(PLANTED_STOCKOUT_START)

    out_on_hand = np.empty((len(days), pairs), dtype=np.int64)
    out_inbound = np.empty((len(days), pairs), dtype=np.int64)
    for t, day in enumerate(days):
        arriving = arrive_in == 0
        on_hand = on_hand + np.where(arriving, pending_qty, 0)
        pending_qty = np.where(arriving, 0, pending_qty)
        arrive_in = np.where(arrive_in >= 0, arrive_in - 1, -1)

        on_hand = np.maximum(on_hand - rng.poisson(demand_rate), 0)

        need = (on_hand <= reorder_point) & (pending_qty == 0)
        pending_qty = np.where(need, reorder_qty, pending_qty)
        arrive_in = np.where(need, lead_time, arrive_in)

        if day >= planted_from:
            on_hand = np.where(planted_mask, 0, on_hand)
            pending_qty = np.where(planted_mask, 0, pending_qty)
            arrive_in = np.where(planted_mask, -1, arrive_in)

        out_on_hand[t] = on_hand
        out_inbound[t] = pending_qty

    return {
        "snapshot_date": np.repeat(days, pairs),
        "product_id": np.tile(product_id, len(days)),
        "warehouse_id": np.tile(warehouse_id, len(days)),
        "on_hand_units": out_on_hand.reshape(-1),
        "inbound_units": out_inbound.reshape(-1),
    }


def generate(seed: int = DEFAULT_SEED) -> dict[str, pa.Table]:
    """Build every table in memory. Same seed -> identical tables."""
    rng = np.random.default_rng(seed)
    customers = _customers(rng)
    products = _products(rng)
    campaigns = _campaigns(rng)
    spend = _spend(rng, campaigns)
    orders = _orders(rng, customers, campaigns)
    items = _order_items(rng, orders, products)
    returns = _returns(rng, orders, items, products)
    warehouses = _warehouses()
    inventory = _inventory(rng, products, warehouses)

    orders_tbl = pa.table(
        {
            **{k: v for k, v in orders.items() if k != "campaign_id"},
            "campaign_id": pa.array(orders["campaign_id"], mask=orders["campaign_id"] < 0),
        }
    )
    returns_tbl = pa.table(
        {
            **{k: v for k, v in returns.items() if k not in ("refund_amount", "status")},
            "refund_amount": pa.array(
                returns["refund_amount"], mask=np.isnan(returns["refund_amount"])
            ),
            "status": returns["status"],
        }
    )
    return {
        "customers": pa.table(customers),
        "products": pa.table(products),
        "orders": orders_tbl,
        "order_items": pa.table(items),
        "returns": returns_tbl,
        "warehouses": pa.table(warehouses),
        "inventory_daily": pa.table(inventory),
        "campaigns": pa.table(campaigns),
        "marketing_spend_daily": pa.table(spend),
    }


def write(tables: dict[str, pa.Table], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        pq.write_table(table, out_dir / f"{name}.parquet")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate the synthetic warehouse as Parquet.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=Path("data/warehouse"))
    args = parser.parse_args(argv)
    tables = generate(args.seed)
    write(tables, args.out)
    for name in TABLES:
        print(f"{name:<24}{tables[name].num_rows:>10,} rows")
    print(f"wrote {args.out} (seed={args.seed}, as_of={AS_OF})")


if __name__ == "__main__":
    main()
