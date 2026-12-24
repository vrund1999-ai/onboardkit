import pytest
from _pytest.outcomes import Failed, Skipped
from sqlalchemy import Connection, text

from onboardkit.db.engine import make_engine
from onboardkit.db.settings import LOCAL_DATABASE_URL, database_url, safe_url
from tests.db.support import TEST_DATABASE_PREFIX, database_unavailable, require_test_database


def test_the_url_comes_from_the_environment_or_the_local_default() -> None:
    set_url = "postgresql+psycopg://someone:secret@db.example.test:6000/other"
    assert database_url({"ONBOARDKIT_DATABASE_URL": set_url}) == set_url
    assert database_url({}) == LOCAL_DATABASE_URL
    assert database_url({"ONBOARDKIT_DATABASE_URL": ""}) == LOCAL_DATABASE_URL


def test_the_password_is_never_shown() -> None:
    url = "postgresql+psycopg://someone:hunter2@localhost:5432/other"
    assert "hunter2" not in safe_url(url)
    assert "hunter2" not in repr(make_engine(url))


@pytest.mark.parametrize("name", ["onboardkit", "postgres", "my_onboardkit_test_1", ""])
def test_a_database_that_is_not_a_test_database_is_refused(name: str) -> None:
    url = f"postgresql+psycopg://onboardkit:hunter2@localhost:5432/{name}"
    with pytest.raises(RuntimeError, match="refusing to run") as refused:
        require_test_database(url)
    assert "hunter2" not in str(refused.value)


def test_a_missing_server_skips_locally_and_fails_in_ci() -> None:
    with pytest.raises(Skipped, match="docker compose up -d db"):
        database_unavailable("connection refused", {})
    with pytest.raises(Failed, match="no database server in CI"):
        database_unavailable("connection refused", {"CI": "true"})


@pytest.mark.db
def test_the_fixtures_give_a_working_throwaway_database(db_connection: Connection) -> None:
    assert db_connection.execute(text("SELECT 1")).scalar_one() == 1
    name = db_connection.execute(text("SELECT current_database()")).scalar_one()
    assert name.startswith(TEST_DATABASE_PREFIX)
    version = db_connection.execute(text("SHOW server_version_num")).scalar_one()
    assert int(version) // 10000 == 16


@pytest.mark.db
@pytest.mark.parametrize("run", [1, 2])
def test_each_test_is_rolled_back(db_connection: Connection, run: int) -> None:
    db_connection.execute(text("CREATE TABLE leftover (id int)"))
