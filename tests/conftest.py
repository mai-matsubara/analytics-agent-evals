import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from analytics_agent_evals import datagen, telemetry
from analytics_agent_evals.warehouse import connect


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("warehouse")
    datagen.write(datagen.generate(datagen.DEFAULT_SEED), out)
    return out


@pytest.fixture(scope="session")
def con(data_dir):
    return connect(data_dir)


@pytest.fixture(scope="session")
def scalar(con):
    def _scalar(sql: str):
        return con.execute(sql).fetchone()[0]

    return _scalar


_EXPORTER = InMemorySpanExporter()


@pytest.fixture(scope="session", autouse=True)
def _tracing():
    telemetry.use_exporter(_EXPORTER)


@pytest.fixture
def spans():
    """Spans finished during the test, oldest first."""
    _EXPORTER.clear()
    yield _EXPORTER
