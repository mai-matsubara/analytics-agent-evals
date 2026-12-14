import pytest

from analytics_agent_evals import datagen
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
