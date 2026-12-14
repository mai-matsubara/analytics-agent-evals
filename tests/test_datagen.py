"""Determinism and data invariants of the synthetic warehouse."""

import json

import pytest

from analytics_agent_evals import datagen
from analytics_agent_evals.gold import FINGERPRINT_FILE
from analytics_agent_evals.warehouse import connect, data_fingerprint


def test_same_seed_same_data(tmp_path, con):
    datagen.write(datagen.generate(datagen.DEFAULT_SEED), tmp_path)
    assert data_fingerprint(connect(tmp_path)) == data_fingerprint(con)


def test_different_seed_different_data(tmp_path, con):
    datagen.write(datagen.generate(datagen.DEFAULT_SEED + 1), tmp_path)
    assert data_fingerprint(connect(tmp_path))["orders"] != data_fingerprint(con)["orders"]


def test_matches_pinned_fingerprint(con):
    """Fails if the generator changed without `uv run aae-gold --update`."""
    assert data_fingerprint(con) == json.loads(FINGERPRINT_FILE.read_text())


@pytest.mark.parametrize(
    "child, parent",
    [
        ("orders.customer_id", "customers.customer_id"),
        ("order_items.order_id", "orders.order_id"),
        ("order_items.product_id", "products.product_id"),
        ("returns.order_item_id", "order_items.order_item_id"),
        ("inventory_daily.product_id", "products.product_id"),
        ("inventory_daily.warehouse_id", "warehouses.warehouse_id"),
        ("orders.campaign_id", "campaigns.campaign_id"),
        ("marketing_spend_daily.campaign_id", "campaigns.campaign_id"),
    ],
)
def test_foreign_keys(scalar, child, parent):
    ct, cc = child.split(".")
    pt, pc = parent.split(".")
    orphans = scalar(
        f"SELECT COUNT(*) FROM {ct} WHERE {cc} IS NOT NULL AND {cc} NOT IN (SELECT {pc} FROM {pt})"
    )
    assert orphans == 0


@pytest.mark.parametrize(
    "table, key",
    [
        ("customers", "customer_id"),
        ("products", "product_id"),
        ("orders", "order_id"),
        ("order_items", "order_item_id"),
        ("returns", "return_id"),
        ("returns", "order_item_id"),
        ("inventory_daily", "snapshot_date, product_id, warehouse_id"),
        ("marketing_spend_daily", "spend_date, campaign_id"),
    ],
)
def test_unique_keys(scalar, table, key):
    assert scalar(f"SELECT COUNT(*) - COUNT(DISTINCT ({key})) FROM {table}") == 0


def test_return_quantity_within_line(scalar):
    assert (
        scalar(
            "SELECT COUNT(*) FROM returns r JOIN order_items oi USING (order_item_id) "
            "WHERE r.quantity < 1 OR r.quantity > oi.quantity"
        )
        == 0
    )


def test_returns_after_order_and_before_as_of(scalar):
    assert (
        scalar(
            "SELECT COUNT(*) FROM returns r JOIN order_items oi USING (order_item_id) "
            "JOIN orders o USING (order_id) "
            f"WHERE r.returned_at < o.ordered_at OR r.return_date > DATE '{datagen.AS_OF}'"
        )
        == 0
    )


def test_no_returns_on_cancelled_orders(scalar):
    assert (
        scalar(
            "SELECT COUNT(*) FROM returns r JOIN order_items oi USING (order_item_id) "
            "JOIN orders o USING (order_id) WHERE o.status = 'cancelled'"
        )
        == 0
    )


def test_refund_only_when_refunded(scalar):
    assert (
        scalar(
            "SELECT COUNT(*) FROM returns WHERE (status = 'refunded') <> (refund_amount IS NOT NULL)"
        )
        == 0
    )


def test_order_date_matches_timestamp(scalar):
    assert scalar("SELECT COUNT(*) FROM orders WHERE CAST(ordered_at AS DATE) <> order_date") == 0


def test_data_window(scalar):
    assert str(scalar("SELECT MIN(order_date) FROM orders")) == str(datagen.START_DATE)
    assert str(scalar("SELECT MAX(order_date) FROM orders")) == str(datagen.AS_OF)
    assert str(scalar("SELECT MAX(snapshot_date) FROM inventory_daily")) == str(datagen.AS_OF)


# --- the traps must actually be present, or the eval cannot detect the mistakes ---


def test_trap_test_customers_place_orders(scalar):
    share = scalar("SELECT AVG(c.is_test::INT) FROM orders o JOIN customers c USING (customer_id)")
    assert 0.03 < share < 0.15


def test_trap_cancelled_orders(scalar):
    assert scalar("SELECT AVG((status = 'cancelled')::INT) FROM orders") > 0.02


def test_trap_partial_and_rejected_returns(scalar):
    assert (
        scalar(
            "SELECT COUNT(*) FROM returns r JOIN order_items oi USING (order_item_id) "
            "WHERE r.quantity < oi.quantity"
        )
        > 50
    )
    assert scalar("SELECT COUNT(*) FROM returns WHERE status = 'rejected'") > 50


def test_trap_storefront_vs_marketing_channel_names_differ(scalar):
    shared = scalar(
        "SELECT COUNT(*) FROM (SELECT DISTINCT channel FROM orders "
        "INTERSECT SELECT DISTINCT channel FROM campaigns)"
    )
    assert shared == 0


def test_trap_recent_cohort_is_immature(scalar):
    """Returns lag orders, so November's observed rate is visibly below October's."""
    rate = (
        "SELECT SUM(COALESCE(r.quantity, 0)) / SUM(oi.quantity) "
        "FROM order_items oi JOIN orders o USING (order_id) "
        "LEFT JOIN returns r ON r.order_item_id = oi.order_item_id AND r.status <> 'rejected' "
        "WHERE o.status <> 'cancelled' AND date_trunc('month', o.order_date) = DATE '{m}'"
    )
    assert scalar(rate.format(m="2026-11-01")) < 0.8 * scalar(rate.format(m="2026-10-01"))
