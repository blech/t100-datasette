import pytest

from tests.helpers import add_segments, file_airports, get, make_datasette
from tests.test_routes_by_year import seg

TABLES = ["t100_domestic", "t100_international", "family_year", "openflights_airports", "aircraft_group_band_year"]


@pytest.fixture
def ds(db_path, monkeypatch):
    monkeypatch.setenv("T100_GUARD", "1")  # serve_public.sh sets it; a local server leaves the guard off
    add_segments(db_path, "t100_international", [seg("ATL", "LHR", 2019, 12, 2000)])
    file_airports(db_path)
    return make_datasette(db_path)


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("ext", ["", ".json"])
@pytest.mark.parametrize("query", ["_next=5", "origin=ATL&_next=1234&month=5", "_facet=month", "_facet_array=x", "_facet_date=y"])
def test_deep_paging_and_facets_on_the_big_tables_are_refused(ds, table, ext, query):
    r = get(ds, f"/t100/{table}{ext}?{query}")
    assert r.status_code == 403
    assert "text/plain" in r.headers["content-type"]
    assert "paging" in r.text.lower()


@pytest.mark.parametrize("table", TABLES)
def test_the_first_page_of_a_big_table_still_works(ds, table):
    assert get(ds, f"/t100/{table}?origin=ATL").status_code == 200
    assert get(ds, f"/t100/{table}.json?origin=ATL&_size=5").status_code == 200


def test_canned_queries_and_site_pages_are_not_affected(ds):
    assert get(ds, "/t100/routes_by_year.json?origin=ATL&_shape=objects").status_code == 200
    assert get(ds, "/airports/ATL?_next=1").status_code == 200


def test_robots_txt_keeps_crawlers_out_of_the_data_pages_only(ds):
    r = get(ds, "/robots.txt")
    assert r.status_code == 200 and "text/plain" in r.headers["content-type"]
    lines = r.text.splitlines()
    assert "User-agent: *" in lines
    assert "Disallow: /t100/" in lines
    assert "Disallow: /t_avia/" in lines
    everyone = r.text.split("User-agent: *")[1].splitlines()
    assert "Disallow: /" not in everyone
    assert "User-agent: meta-externalagent" in lines


def test_a_row_page_and_a_canned_query_with_a_year_are_not_mistaken_for_paging(ds):
    assert get(ds, "/t100/family_year/2019,Boeing%20737?_hide_sql=1").status_code != 403


@pytest.mark.parametrize("query", ["_next=5", "_facet=month"])
def test_a_local_server_without_the_guard_setting_allows_paging_and_facets(ds, monkeypatch, query):
    monkeypatch.delenv("T100_GUARD")
    assert get(ds, f"/t100/t100_domestic?{query}").status_code != 403


def test_robots_txt_is_served_either_way(ds, monkeypatch):
    monkeypatch.delenv("T100_GUARD")
    assert get(ds, "/robots.txt").status_code == 200


def test_the_public_server_script_turns_the_guard_on():
    from pathlib import Path
    assert "T100_GUARD=1" in (Path(__file__).resolve().parent.parent / "serve_public.sh").read_text()


@pytest.mark.parametrize("query", ["_next=5", "_facet=year"])
def test_the_european_tables_are_guarded_too(query):
    from plugins.t100_guard import is_expensive
    assert is_expensive("/t_avia/route_month.json", query) and is_expensive("/t_avia/route_year", query)
    assert not is_expensive("/t_avia/route_month.json", "airport=EGLL")


META = [
    "meta-externalagent/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)",
    "Meta-ExternalFetcher/1.1",
    "meta-webindexer/1.1",
    "Mozilla/5.0 (compatible; FacebookBot/1.0)",
]


@pytest.mark.parametrize("agent", META)
@pytest.mark.parametrize("path", ["/", "/airports/ATL", "/t100/routes_by_year.json?origin=ATL", "/t100/carriers/1"])
def test_metas_crawlers_are_refused(ds, agent, path):
    r = get(ds, path, headers={"user-agent": agent})
    assert r.status_code == 403 and "crawler" in r.text


def test_metas_crawlers_can_read_robots_txt(ds):
    assert get(ds, "/robots.txt", headers={"user-agent": META[0]}).status_code == 200


@pytest.mark.parametrize("agent", ["facebookexternalhit/1.1", "Mozilla/5.0 (Macintosh) Firefox/140.0", "Googlebot/2.1"])
def test_link_previews_browsers_and_other_crawlers_are_not_refused(ds, agent):
    assert get(ds, "/t100/routes_by_year.json?origin=ATL", headers={"user-agent": agent}).status_code == 200


def test_a_local_server_without_the_guard_setting_allows_metas_crawlers(ds, monkeypatch):
    monkeypatch.delenv("T100_GUARD")
    assert get(ds, "/t100/routes_by_year.json?origin=ATL", headers={"user-agent": META[0]}).status_code == 200
