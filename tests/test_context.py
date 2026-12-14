"""The semantic context must describe exactly the warehouse that exists."""

from analytics_agent_evals.context import load_metrics, load_schema, validate


def test_context_matches_warehouse(con):
    assert validate(load_schema(), load_metrics(), con) == []


def test_every_table_in_a_domain():
    schema = load_schema()
    covered = {t for d in schema.domains.values() for t in d.tables}
    assert covered == set(schema.tables)


def test_three_domains_with_metrics():
    schema, metrics = load_schema(), load_metrics()
    assert len(schema.domains) == 3
    assert {m.domain for m in metrics.metrics.values()} == set(schema.domains)


def test_maturity_rule_on_return_rates():
    metrics = load_metrics().metrics
    assert metrics["unit_return_rate"].maturity_days == 30
    assert metrics["order_return_rate"].maturity_days == 30


def test_maturity_boundary_is_inclusive():
    """last order date <= as_of - 30 days is final: October is, November is not."""
    import datetime as dt

    from analytics_agent_evals.cases import load_cases

    schema, metrics = load_schema(), load_metrics()
    cutoff = schema.as_of - dt.timedelta(days=metrics.metrics["unit_return_rate"].maturity_days)
    assert cutoff == dt.date(2026, 10, 31)
    caveats = " ".join(metrics.metrics["unit_return_rate"].caveats)
    assert "<= as_of - maturity_days" in caveats and "decline" in caveats
    windows = {c.id: c.time_window for c in load_cases()}
    assert windows["q002"][1] <= cutoff and windows["q010"][1] > cutoff


def test_returned_units_is_dated_by_return_date():
    m = load_metrics().metrics["returned_units"]
    assert m.date_column == "returns.return_date"
    assert "valid_returns" in m.filters and "exclude_test_customers" in m.filters
