import re
import sqlite3

from tests.helpers import get, put_airport_years
from tests.test_europe import both  # noqa: F401 (a fixture)
from tests.test_home_queries import apt, carrier
from tests.test_home_stories import eng
from tests.test_rollup_queries import put


def load(db_path):
    put_airport_years(db_path, [apt(2025, "ATL", "Atlanta, GA", 34, 51_508_668), apt(2025, "DFW", "Dallas/Fort Worth, TX", 74, 41_309_075),
                                         apt(2025, "ORD", "Chicago, IL", 41, 40_755_119)])
    put(db_path, "aircraft_group_band_year", [
        dict(year=y, aircraft_group=g, distance_band=3000, domestic=0, service_class="F", deps=d, seats=0, passengers=0, freight=0)
        for y, g, d in [(1990, "6", 19), (1990, "8", 81), (2025, "6", 94), (2025, "8", 6)]])
    put(db_path, "carrier_group_year", [carrier(1990, "A", 50), carrier(1990, "B", 50), carrier(2025, "A", 60), carrier(2025, "B", 40)])
    put(db_path, "carrier_group", [dict(airline_id="A", group_id="A", group_name="A", airline_name="Alpha Airlines")])


def test_home_page_tells_the_three_stories(ds, db_path):
    load(db_path)
    html = get(ds, "/").text
    headings = [re.sub(r"<[^>]+>", "", h) for h in re.findall(r"<h2[^>]*>(.*?)</h2>", html)]
    assert headings == ["US airports", "US airlines", "US aircraft"]
    for section in ["airports", "aircraft", "airlines"]:  # each heading opens its section
        assert f'<h2 id="{section}-heading"><a href="/{section}">' in html, section
    assert re.search(r'Atlanta, GA \(<abbr title="[^"]*">ATL</abbr>\)', html) and "51.5 million" in html
    assert re.search(r'Chicago, IL \(<abbr title="[^"]*">ORD</abbr>\)', html)  # each code marked, with its airport on hover
    assert "81%" in html and "94%" in html
    assert "Alpha Airlines 60.0%" in html
    for href in ["/airports", "/airports/globe", "/aircraft/groups", "/aircraft", "/airlines", "/about"]:
        assert f'href="{href}"' in html, href
    assert "/static/home/main.js" in html and 'data-max-year="2025"' in html
    assert html.count('class="section"') == 3


def test_each_front_page_section_ends_with_its_sections_views(ds):
    from plugins.t100_globe import views_for
    html = get(ds, "/").text
    for section in ["airports", "aircraft", "airlines"]:
        body = re.search(rf'aria-labelledby="{section}-heading">(.*?)</section>', html, re.S).group(1)
        views = re.search(r'<nav class="views more"[^>]*>(.*?)</nav>', body, re.S).group(1)
        links = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', views)
        assert links == [(v["href"], v["label"]) for v in views_for(f"/{section}")], section
        assert "aria-current" not in views and "<strong" not in views  # none is the page you're on
    assert "→" not in html


def test_home_page_without_data_still_renders(ds):
    r = get(ds, "/")
    assert r.status_code == 200
    assert "million" not in r.text and "US airlines" in r.text and 'href="/airlines"' in r.text


def test_root_with_table_params_redirects_to_airports(ds):
    r = get(ds, "/?year=2019&sort=deps")
    assert r.status_code == 301 and r.headers["location"] == "/airports?year=2019&sort=deps"
    assert get(ds, "/?sort=seats").headers["location"] == "/airports?sort=seats"
    assert get(ds, "/?theme=night").status_code == 200


def test_home_page_survives_a_failing_query(ds, db_path):
    # a derived table missing (say, mid-rebuild) costs that section its numbers, not the whole page
    load(db_path)
    conn = sqlite3.connect(db_path)
    conn.execute("DROP TABLE carrier_group_year")
    conn.commit()
    conn.close()
    r = get(ds, "/")
    assert r.status_code == 200
    assert "51.5 million" in r.text and "four biggest airlines" not in r.text


def test_the_front_page_has_the_european_airports_where_their_data_is(ds, both, db_path):  # noqa: F811
    from plugins.t100_globe import views_for
    for app in (ds, both):
        assert "<title>Air traffic databases, 1990–2025 · T100</title>" in get(app, "/").text
    without = get(ds, "/").text
    assert "europe" not in without.lower() and "Eurostat" not in without
    conn = sqlite3.connect(both.databases["t_avia"].path)
    conn.execute("INSERT INTO airport_info SELECT 'EHAM', 'AMS', 'Schiphol', 'Amsterdam', 'Netherlands', 'NL', 52.3, 4.8, 0, 1, 0, 2024, 2024")
    conn.executemany("INSERT INTO route_year (airport, other, year, source, domestic, passengers) VALUES (?, 'KJFK', 2024, 'eurostat', 0, ?)",
                     [("EGLL", 83_700_000), ("LFPG", 66_000_000), ("EHAM", 63_900_000)])
    conn.commit()
    conn.close()
    html = get(both, "/").text
    section = re.search(r'aria-labelledby="europe-heading">(.*?)</section>', html, re.S).group(1)
    assert 'href="/airports/europe">European airports</a>' in section
    assert re.search(r'in 2024 was London \(<abbr title="[^"]*LHR · EGLL[^"]*">LHR</abbr>\), with 83.7 million', section) and "in 3 countries" in section
    assert 'data-year="2024" data-reporting="250 528 826"' in section  # France, the Netherlands and the UK, as the borders file numbers them
    links = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', re.search(r"<nav.*?</nav>", section, re.S).group(0))
    assert links == [(v["href"], v["label"]) for v in views_for("/airports/europe")]
    assert "Eurostat" in html.split('class="site-footer"')[1]


def test_the_european_section_survives_having_no_figures(both):  # noqa: F811
    html = get(both, "/").text  # the tiny database has nothing for 2024
    assert 'id="europe-map-box"' in html and "countries report" not in html
