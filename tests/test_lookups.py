"""The airport and route pages drawn from memory (plugins/t100_lookups.py) are the pages SQLite would have drawn, without the queries."""
import pytest
from datasette.database import Database

from tests.helpers import add_segments, file_airports, get, make_datasette
from tests.test_routes_by_year import seg

PAGES = ["/airports/ATL/LHR", "/airports/ATL/LHR/2019", "/airports/ATL/LHR/2019/table", "/airports/LHR/ATL/table?dir=out",
         "/airports/ATL/destinations", "/airports/LHR/changes", "/airports/LHR/globe"]


@pytest.fixture
def ds(db_path):
    add_segments(db_path, "t100_international", [seg("ATL", "LHR", 2019, 12, 2000), seg("LHR", "ATL", 2019, 12, 2000)])
    file_airports(db_path)
    return make_datasette(db_path)


def built(ds, db_path):
    from t100_lookups import build
    get(ds, "/robots.txt")  # start-up puts plugins/ on the path
    return build(db_path)


@pytest.mark.parametrize("path", PAGES)
def test_a_page_from_memory_is_the_same_page(ds, db_path, path):
    from_sql = get(ds, path)
    ds._t100_lookups = built(ds, db_path)
    from_memory = get(ds, path)
    assert from_sql.status_code == from_memory.status_code
    assert from_sql.text == from_memory.text


@pytest.mark.parametrize("path", PAGES + ["/airports/ZZZ/LHR"])
def test_a_page_from_memory_makes_no_queries(ds, db_path, monkeypatch, path):
    ds._t100_lookups = built(ds, db_path)
    queries = []
    original = Database.execute

    async def counted(self, sql, *args, **kwargs):
        if self.name == "t100":
            queries.append(sql)
        return await original(self, sql, *args, **kwargs)

    monkeypatch.setattr(Database, "execute", counted)
    response = get(ds, path)
    assert response.status_code == (404 if "ZZZ" in path else 200)
    assert queries == []


def test_a_mutable_database_gets_no_lookups(ds):
    get(ds, "/robots.txt")
    from t100_lookups import load, ready
    load(ds)
    assert ready(ds) is None
