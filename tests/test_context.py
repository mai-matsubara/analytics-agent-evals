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
