"""Shared fixtures. The Part C tests build their own database in a temp folder from the
committed CSVs, so the real support_tool/data/daily_brew.db is never touched."""
import pytest

from support_tool import db


@pytest.fixture(scope="session")
def support_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "daily_brew.db"
    connection = db.connect(path)  # missing, so it's built from the CSVs
    yield connection
    connection.close()
