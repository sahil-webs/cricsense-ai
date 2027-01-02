import pytest

from ingest.load import DEFAULT_DB


@pytest.fixture(scope="session")
def real_data():
    if not DEFAULT_DB.exists():
        pytest.skip("Needs the real database: python -m ingest.load")
