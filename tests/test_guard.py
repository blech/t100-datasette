import pytest

from tests import helpers
from tests.helpers import add_segments, file_airports, make_datasette
from tests.test_routes_by_year import seg

ON_SITE = {"cookie": "t100_js=1"}


def get(ds, path, headers=None):
    """A request as one of the site's own pages makes it."""
    return helpers.get(ds, path, {**ON_SITE, **(headers or {})})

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


def shed(paths, fail=False, lookups=None):
    """Hold each of paths' requests open inside the app in turn, and return the status each got: 200 if it reached the app."""
    import asyncio
    from plugins.t100_guard import asgi_wrapper

    async def run():
        release = asyncio.Event()

        async def app(scope, receive, send):
            await release.wait()
            if fail:
                raise RuntimeError("query failed")
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        from types import SimpleNamespace
        guard = asgi_wrapper(SimpleNamespace(_t100_lookups=lookups))(app)

        async def request(path, seen):
            async def send(message):
                if message["type"] == "http.response.start":
                    seen.update(status=message["status"], headers=dict(message["headers"]))
            try:
                await guard({"type": "http", "path": path, "query_string": b"", "headers": [(b"cookie", b"t100_js=1")]}, None, send)
            except RuntimeError:
                seen["status"] = "raised"

        async def batch(batch_paths):
            release.clear()
            results, tasks = [], []
            for path in batch_paths:
                results.append({})
                tasks.append(asyncio.create_task(request(path, results[-1])))
                await asyncio.sleep(0.01)
            release.set()
            await asyncio.gather(*tasks)
            return results

        return [await batch(group) for group in paths]

    return asyncio.run(run())


@pytest.fixture
def two_at_a_time(monkeypatch):
    monkeypatch.setenv("T100_GUARD", "1")
    monkeypatch.setenv("T100_MAX_IN_FLIGHT", "2")
    monkeypatch.setattr("plugins.t100_guard.WAIT_SECONDS", 0)


def test_a_request_over_the_limit_is_served_if_a_slot_frees_while_it_waits(two_at_a_time, monkeypatch):
    monkeypatch.setattr("plugins.t100_guard.WAIT_SECONDS", 2)
    [results] = shed([["/a", "/b", "/c"]])  # all held until the third has arrived, then let go
    assert [r["status"] for r in results] == [200, 200, 200]


def test_requests_over_the_limit_get_an_uncacheable_503(two_at_a_time):
    [results] = shed([["/airports/ATL", "/t100/route.json", "/airports/ATL/LHR", "/"]])
    assert [r["status"] for r in results] == [200, 200, 503, 503]
    assert results[2]["headers"][b"retry-after"] == b"30"
    assert results[2]["headers"][b"cache-control"] == b"no-store"


def test_static_files_and_robots_are_neither_counted_nor_refused(two_at_a_time):
    [results] = shed([["/static/a.js", "/robots.txt", "/-/static/app.css", "/airports/ATL", "/airports/LAX", "/static/b.js"]])
    assert [r["status"] for r in results] == [200] * 6


def test_slots_come_back_when_requests_finish(two_at_a_time):
    assert [[r["status"] for r in batch] for batch in shed([["/a", "/b", "/c"], ["/d", "/e", "/f"]])] == [[200, 200, 503]] * 2


def test_slots_come_back_when_requests_fail(two_at_a_time):
    assert [[r["status"] for r in batch] for batch in shed([["/a", "/b"], ["/c", "/d"]], fail=True)] == [["raised"] * 2] * 2


def test_a_limit_of_zero_turns_shedding_off(two_at_a_time, monkeypatch):
    monkeypatch.setenv("T100_MAX_IN_FLIGHT", "0")
    assert [r["status"] for r in shed([["/a"] * 10])[0]] == [200] * 10


def test_a_local_server_without_the_guard_setting_does_not_shed(two_at_a_time, monkeypatch):
    monkeypatch.delenv("T100_GUARD")
    assert [r["status"] for r in shed([["/a"] * 10])[0]] == [200] * 10


@pytest.mark.parametrize("path", ["/airports/OLH/ADQ", "/airports/SFO/LHR/2019", "/airports/SFO/LHR/2019/table", "/airports/VCE/LGA/table",
                                  "/airports/PSC/destinations", "/airports/PSC/changes", "/airports/ACV/globe"])
def test_pages_drawn_from_memory_have_their_own_limit(two_at_a_time, monkeypatch, path):
    import sys
    sys.path.insert(0, "plugins")
    monkeypatch.setattr("plugins.t100_guard.MAX_IN_MEMORY", 3)
    busy = ["/t100/route.json"] * 2
    [results] = shed([busy + [path] * 4], lookups=object())
    assert [r["status"] for r in results] == [200, 200, 200, 200, 200, 503]


@pytest.mark.parametrize("path", ["/airports/PSC", "/airports/cities/30980/30397", "/airports/europe/LHR/DXB", "/t100/route.json"])
def test_pages_that_query_stay_under_the_main_limit(two_at_a_time, path):
    [results] = shed([[path] * 3], lookups=object())
    assert [r["status"] for r in results] == [200, 200, 503]


def test_until_the_lookups_are_ready_every_page_is_under_the_main_limit(two_at_a_time):
    [results] = shed([["/airports/OLH/ADQ"] * 3])
    assert [r["status"] for r in results] == [200, 200, 503]


DATA_PATHS = ["/t100/routes_by_year.json?origin=ATL", "/t100/routes_by_year.csv?origin=ATL", "/t100/routes_by_year?origin=ATL&_hide_sql=1",
              "/t100/t100_domestic", "/t100/family_year/2019,Boeing%20737", "/t_avia/route_by_month.json?origin=LHR", "/%74100/routes_by_year.json?origin=ATL",
              "/airports/cities/30397/30194?a=ATL", "/airports/cities/30397/30194?b=DFW&year=2019", "/airports/cities/30397/30194?year=2019", "/airports/%63ities/30397/30194?a=ATL"]


# a Referer and Sec-Fetch-Site cost a scraper nothing to send, and the one this is for sends them
@pytest.mark.parametrize("path", DATA_PATHS)
@pytest.mark.parametrize("headers", [{}, {"referer": "http://localhost/airports/ATL"}, {"sec-fetch-site": "same-origin"},
                                     {"cookie": "other=1"}, {"cookie": "not_t100_js=1"}, {"cookie": "t100_js="}])
def test_requests_without_the_scripts_cookie_are_refused(ds, path, headers):
    r = helpers.get(ds, path, headers)
    assert r.status_code == 403
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("cookie", ["t100_js=1", "theme=dark; t100_js=1", "t100_js=1; other=x"])
@pytest.mark.parametrize("path", ["/t100/routes_by_year.json?origin=ATL&_shape=objects", "/t100/routes_by_year.csv?origin=ATL", "/t100/t100_domestic"])
def test_requests_with_the_scripts_cookie_are_served(ds, path, cookie):
    assert helpers.get(ds, path, {"cookie": cookie}).status_code == 200


def test_a_city_pair_with_settings_is_served_with_the_cookie():
    from plugins.t100_guard import off_site_refusal
    scope = {"path": "/airports/cities/30397/30194", "query_string": b"a=ATL", "headers": [(b"cookie", b"t100_js=1")]}
    assert off_site_refusal(scope) is None


@pytest.mark.parametrize("path, query", [("/airports/cities/30397/30194", b""), ("/airports/cities/30397/30194", b"measure=freight"),
                                         ("/airports/cities/30397", b"year=2019"), ("/airports/cities", b"year=2019"), ("/airports", b"year=2019")])
def test_plain_city_pairs_and_other_pages_need_no_cookie(path, query):
    from plugins.t100_guard import off_site_refusal
    assert off_site_refusal({"path": path, "query_string": query, "headers": []}) is None


@pytest.mark.parametrize("path", ["/t100/routes_by_year?origin=ATL&_hide_sql=1", "/airports/cities/30397/30194?a=ATL"])
def test_a_browser_arriving_cold_gets_a_link_that_sets_the_cookie(ds, path):
    r = helpers.get(ds, path + '&x="><script>alert(1)', {"accept": "text/html,*/*"})
    assert r.status_code == 403 and r.headers["content-type"].startswith("text/html")
    assert 'href="' + path.replace("&", "&amp;") + "&amp;x=" in r.text
    assert "t100_js=1" in r.text and "onclick" in r.text
    assert "<script>alert" not in r.text


@pytest.mark.parametrize("ext", [".json", ".csv"])
def test_an_export_arriving_cold_gets_plain_text(ds, ext):
    r = helpers.get(ds, f"/t100/routes_by_year{ext}?origin=ATL", {"accept": "text/html,*/*"})
    assert r.status_code == 403 and r.headers["content-type"].startswith("text/plain")


@pytest.mark.parametrize("path", ["/", "/airports/ATL", "/about", "/robots.txt"])
def test_the_sites_own_pages_need_no_cookie(ds, path):
    assert helpers.get(ds, path).status_code != 403


@pytest.mark.parametrize("path", ["/", "/airports/ATL", "/about", "/aircraft/makers", "/t100"])
def test_every_page_sets_the_cookie_from_a_script_before_any_other_script_runs(ds, path):
    r = get(ds, path)
    head = r.text.split("</head>")[0]
    assert 'document.cookie = "t100_js=1; path=/; max-age=31536000; SameSite=Lax"' in head


def test_the_server_never_hands_the_cookie_out(ds):
    for path in ("/", "/airports/ATL", "/t100/routes_by_year.json?origin=ATL"):
        assert "t100_js" not in helpers.get(ds, path).headers.get("set-cookie", "")


def test_refused_requests_do_not_take_a_slot(two_at_a_time):
    import asyncio
    from types import SimpleNamespace
    from plugins.t100_guard import asgi_wrapper

    async def run():
        release = asyncio.Event()
        statuses = []

        async def app(scope, receive, send):
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        async def send(message):
            if message["type"] == "http.response.start":
                statuses.append(message["status"])

        guard = asgi_wrapper(SimpleNamespace(_t100_lookups=None))(app)
        ask = lambda path, headers: guard({"type": "http", "path": path, "query_string": b"", "headers": headers}, None, send)
        held = [asyncio.create_task(ask("/about", [])) for _ in range(2)]
        await asyncio.sleep(0.05)
        await ask("/t100/route.json", [(b"referer", b"http://localhost/")])  # both slots are taken, and it is still a 403, not a 503
        refused = list(statuses)
        release.set()
        await asyncio.gather(*held)
        return refused

    assert asyncio.run(run()) == [403]


def test_a_local_server_without_the_guard_setting_serves_data_to_anyone(ds, monkeypatch):
    monkeypatch.delenv("T100_GUARD")
    assert helpers.get(ds, "/t100/routes_by_year.json?origin=ATL").status_code == 200
