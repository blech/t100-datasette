# The European airports' pages (/airports/europe/...): the T-100 airport pages' own templates and scripts, reading the t_avia
# database (build_t_avia.py: Eurostat's route tables, with the CAA's for UK airports) instead of t100. Without t_avia.db
# loaded they answer 404, so the T-100 site is unchanged. Design: docs/superpowers/specs/2026-11-18-european-airports-design.md;
# what was decided while building it: docs/superpowers/plans/2026-11-18-european-airports.md.
import csv
import re
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

from datasette import hookimpl
from datasette.utils.asgi import NotFound, Response
from markupsafe import Markup

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t100_direction import DIRECTION_CHOICES_AIRPORT, DIRECTION_CHOICES_ROUTE, parse_dir, route_count_word, route_heading  # noqa: E402
from t100_distances import BIN_MILES, axis_max, check_margins  # noqa: E402

DATABASE = "t_avia"
BASE = "/airports/europe"  # inside the Airports section, beside /airports/cities and /airports/countries
CODE = r"[A-Za-z0-9]{3,4}"  # IATA, or ICAO where an airport has none
PAX_FLOOR = 10_000  # a destination's passengers a year, both ways: the European pages' default "at least"
DEFAULT_YEAR = 2024  # the last year most of Eurostat's countries have
INDEX_SORTS = {"passengers": "Passengers", "flights": "Flights", "destinations": "Destinations", "freight": "Freight"}  # the index's columns to rank by
# an airport whose code a newer one took over, with its history: Eurostat files both under the one ICAO code, so the newer
# airport's pages carry the older one's years, said so in its note, and the older code's pages lead there
INHERITED = {
    "BER": {"code": "SXF", "name": "Berlin Schönefeld", "until": "October 2020", "took": "code and site",
            "why": "Eurostat files both under one code"},
    "IST": {"code": "ISL", "name": "Istanbul Atatürk", "until": "April 2019", "took": "traffic and IATA code",
            "why": "Eurostat files them under two codes, added together here"},
}
FORMER = {v["code"]: k for k, v in INHERITED.items()}
# a city's airports that a country reported as one in some years (Eurostat's LF90, given the city's IATA code by
# data/avia_airport_overrides.csv): the combined code's pages and its airports' pages say where the other years are
COMBINED = {"PAR": {"name": "Paris", "parts": ("CDG", "ORY"), "part_names": "Charles de Gaulle and Orly",
                    "years": "1993 and 1996–2000", "routes": "1993–2000"}}
PART_OF = {c: k for k, v in COMBINED.items() for c in v["parts"]}
COUNTRY_SORTS = {"passengers": "Passengers", "flights": "Flights", "airports": "Airports", "freight": "Freight"}  # the countries list's columns
# Eurostat's reporting countries (the file an airport's figures come from: Basel is Switzerland's, Jersey the UK's), by their
# addresses' slugs; Eurostat's own two-letter codes (EL is Greece, UK the United Kingdom)
with (Path(__file__).resolve().parent.parent / "data" / "eurostat_countries.csv").open(encoding="utf-8") as _f:
    # `in_name` reads after "in": in the United Kingdom, in the Netherlands
    COUNTRIES = {r["slug"]: {"code": r["code"], "name": r["name"], "iso_number": r["iso_number"],  # ISO 3166's, the borders file's id
                             "in_name": f"the {r['name']}" if r["name"] in ("United Kingdom", "Netherlands") else r["name"]}
                 for r in csv.DictReader(_f)}
COUNTRY_SLUG = {c["code"]: slug for slug, c in COUNTRIES.items()}
MATRIX_SETTINGS = ("n", "group", "rank", "year", "flown", "scale", "open")


@hookimpl
def register_routes():
    return [
        (r"^/europe$", europe_root),  # a short address for the index
        (r"^/airports/europe$", index_page),
        (r"^/airports/europe/over-time$", top_page("over-time")),
        (r"^/airports/europe/routes$", top_page("routes")),
        (r"^/airports/europe/distances$", top_page("distances")),
        (r"^/airports/europe/globe$", top_page("globe")),
        (r"^/airports/europe/countries$", countries_page),
        (r"^/airports/europe/countries/(?P<slug>[a-z-]+)$", index_page),
        (rf"^/airports/europe/(?P<origin>{CODE})$", europe_view("airport.html", None)),
        (rf"^/airports/europe/(?P<origin>{CODE})/destinations$", europe_view("routes.html", "destinations")),
        (rf"^/airports/europe/(?P<origin>{CODE})/changes$", europe_view("airport_changes.html", "changes")),
        (rf"^/airports/europe/(?P<origin>{CODE})/distances$", europe_view("airport_distances.html", "distances")),
        (rf"^/airports/europe/(?P<origin>{CODE})/globe$", europe_view("globe.html", "map")),
        (rf"^/airports/europe/(?P<origin>{CODE})/(?P<dest>{CODE})(?:/(?P<year>[0-9]{{4}}))?$", route_page),
    ]


async def europe_root():
    return Response.redirect(BASE, status=302)


def database(datasette):
    """The t_avia database, or a 404 when it isn't loaded (the pages exist only beside it)."""
    if DATABASE not in datasette.databases:
        raise NotFound("The European airports' data isn't loaded here")
    return datasette.get_database(DATABASE)


def site_trail(datasette, *steps):
    from t100_globe import trail as t100_trail  # imported late: t100_globe is loaded as a plugin of its own
    return t100_trail(datasette, *steps)


def trail(datasette, *steps):
    return site_trail(datasette, ("airports", "/airports"), ("europe", BASE), *steps)


async def airport(datasette, code):
    """The airports row of a reporting airport, by its code, or None."""
    row = (await database(datasette).execute(
        "SELECT icao, code, name, city, country, country_code, first_year, last_year FROM airport_info WHERE code = ? AND reporting = 1 AND placeholder = 0", [code])).first()
    return dict(row) if row else None


async def caa_years(datasette, icao):
    """The years an airport's figures are the CAA's alone (passengers only), as runs: '1990–1992, 2020–2025'."""
    rows = await database(datasette).execute(
        "SELECT year FROM route_year WHERE airport = ? GROUP BY year HAVING MAX(source = 'eurostat' OR source = 'caa+eurostat') = 0 ORDER BY year", [icao])
    return runs([r[0] for r in rows])


async def on_board_years(datasette, icao):
    """The years most of an airport's passengers are those on board, not carried, as runs: its country reported no
    passengers carried (Turkey before 2023). A route or two counted that way in a year isn't worth saying on the airport."""
    rows = await database(datasette).execute(
        "SELECT year FROM route_year WHERE airport = ? GROUP BY year HAVING SUM(CASE WHEN on_board = 1 THEN passengers END) * 2 > SUM(passengers) ORDER BY year", [icao])
    return runs([r[0] for r in rows])


async def on_board_route_years(datasette, a, b):
    """The years a route's passengers are those on board, as runs."""
    rows = await database(datasette).execute("SELECT year FROM route_year WHERE airport = ? AND other = ? AND on_board = 1 ORDER BY year", [a, b])
    return runs([r[0] for r in rows])


def runs(years):
    """Sorted years as runs: [1990, 1991, 1992, 2020] -> '1990–1992, 2020'."""
    out, start = [], None
    for i, y in enumerate(years):
        if start is None:
            start = y
        if i + 1 == len(years) or years[i + 1] != y + 1:
            out.append(str(start) if start == y else f"{start}–{y}")
            start = None
    return ", ".join(out)


async def t100_years(datasette, code):
    """Whether the airport has T-100 pages too (its flights to and from the US), for a link across."""
    if "t100" not in datasette.databases:
        return False
    row = (await datasette.get_database("t100").execute("SELECT 1 FROM airport_dir_year WHERE airport = ? LIMIT 1", [code])).first()
    return bool(row)


def europe_view(template, crumb):
    """One of a European airport's pages, from the T-100 airport page's template of the same view, told by `europe` which
    database it reads, where its pages are and how it counts."""

    async def view(datasette, request):
        origin = request.url_vars["origin"].upper()
        if template == "airport.html" and any(k in request.args for k in MATRIX_SETTINGS):
            return Response.redirect(f"{BASE}/{origin}/destinations?{request.query_string}", status=301)
        if origin in FORMER:  # SXF's pages are BER's
            path = request.path.replace(f"{BASE}/{request.url_vars['origin']}", f"{BASE}/{FORMER[origin]}", 1)
            return Response.redirect(f"{path}?{request.query_string}" if request.query_string else path, status=302)
        info = await airport(datasette, origin)
        if not info:
            raise NotFound(f"No European airport {origin}")
        first, last = info["first_year"], info["last_year"]
        dir = parse_dir(request.args.get("dir"))
        steps = [(origin, f"{BASE}/{origin}"), (crumb, None)] if crumb else [(origin, None)]
        context = {
            "origin": origin,
            "first_year": first,
            "last_year": last,
            "latest_year": last,
            "min_year": first,
            "max_year": last,
            "crumbs": trail(datasette, *steps),
            "foreign": False,
            "label": airport_label(info),
            "rank_line": "",
            "dir": dir,
            "count_word": "Passengers",
            "dir_choices": DIRECTION_CHOICES_AIRPORT,
            "europe": {
                "database": DATABASE, "base": BASE, "icao": info["icao"], "pax_floor": PAX_FLOOR,
                "caa_years": await caa_years(datasette, info["icao"]),
                "on_board_years": await on_board_years(datasette, info["icao"]),
                "uk": info["icao"].startswith("EG"),
                "inherits": INHERITED.get(origin),
                "combined": combined(origin),
                "t100_href": f"/airports/{origin}" if await t100_years(datasette, origin) else None,
            },
        }
        if template == "airport_distances.html":
            year = request.args.get("year", "")
            opening = DEFAULT_YEAR if first <= DEFAULT_YEAR <= last else last  # the year the page opens on unasked
            year = int(year) if year.isdigit() and first <= int(year) <= last else opening
            context.update({"year": year, "opening_year": opening, "axis_max": await axis_max(datasette), "bin_miles": BIN_MILES, **check_margins(datasette)})
        html = await datasette.render_template(template, context, request=request)
        return Response.html(html)

    return view


def airport_label(info):
    """An airport's subtitle: its name, then city and country, the country linked to its page in the year the airport's
    pages open on (the last year most countries have, or the airport's own last one)."""
    country = info["country"]
    slug = COUNTRY_SLUG.get(info["country_code"])
    if country and slug:
        year = DEFAULT_YEAR if info["first_year"] <= DEFAULT_YEAR <= info["last_year"] else info["last_year"]
        country = Markup('<a href="{}/countries/{}?year={}">{}</a>').format(BASE, slug, year, country)
    place = Markup(", ").join(x for x in (info["city"], country) if x)
    return Markup(" · ").join(p for p in (info["name"], place) if p)


def combined(code):
    """For a combined code (PAR) or one of its airports (CDG), the COMBINED entry, with `code` the combined one and `whole`
    whether this is it; None for any other airport."""
    key = code if code in COMBINED else PART_OF.get(code)
    return key and {**COMBINED[key], "code": key, "whole": key == code}


def top_page(view):
    """One of the European airports' top-level views (over time, routes, distances, the map), from the T-100 Airports
    section's template of the same view, reading t_avia's queries of the same names: each counts a route between two
    reporting airports once (pair_year in build_t_avia.py)."""

    async def page(datasette, request):
        from t100_globe import ROLLUP_PAGES  # imported late: t100_globe is loaded as a plugin of its own
        db = database(datasette)
        first, last = (await db.execute("SELECT MIN(year), MAX(year) FROM route_year")).first()
        opening = DEFAULT_YEAR if first <= DEFAULT_YEAR <= last else last
        europe = {"database": DATABASE, "base": BASE, "pax_floor": PAX_FLOOR}
        crumb = {"over-time": "over time", "globe": "map"}.get(view, view)
        context = {"europe": europe, "crumbs": trail(datasette, (crumb, None))}
        if view in ("over-time", "routes"):
            kind = "airports" if view == "over-time" else "toproutes"
            dir = parse_dir(request.args.get("dir")) if kind == "airports" else ""
            template = "rollup.html"
            context.update({"kind": kind, "page": {**ROLLUP_PAGES[kind], "title": "European " + ROLLUP_PAGES[kind]["title"].lower()},
                            "latest_year": opening, "dir": dir, "dir_choices": DIRECTION_CHOICES_AIRPORT, "region": ""})
        elif view == "distances":
            asked = request.args.get("year", "")
            year = int(asked) if asked.isdigit() and first <= int(asked) <= last else opening
            template = "airport_distances.html"
            context.update({"origin": None, "year": year, "opening_year": opening, "first_year": first, "last_year": last, "axis_max": await axis_max(datasette),
                            "bin_miles": BIN_MILES, **check_margins(datasette)})
        else:
            # the map's years end at the last most countries have: after it only the UK's CAA figures remain
            template = "airports_globe.html"
            context.update({"max_year": opening})
        return Response.html(await datasette.render_template(template, context, request=request))

    return page


async def listing(datasette, request, query, sorts, params):
    """A ranked table's year (asked, else DEFAULT_YEAR), every year, Eurostat's last, sort and rows (with prose figures), for
    the index, a country's page and the countries list."""
    db = database(datasette)
    # the years with rows to list: a country's own, so France has no UK-only 1990 or 2025
    country = params.get("country", "")
    years = [r[0] for r in await db.execute(
        "SELECT DISTINCT r.year FROM route_year r JOIN airport_info a ON a.icao = r.airport"
        " WHERE a.reporting = 1 AND a.placeholder = 0 AND (:country = '' OR a.country_code = :country) ORDER BY r.year DESC",
        {"country": country})]
    year = request.args.get("year", "")
    fallback = DEFAULT_YEAR if DEFAULT_YEAR in years or not years else years[0]
    year = int(year) if year.isdigit() and int(year) in years else fallback
    eurostat_last = (await db.execute("SELECT MAX(year) FROM route_year WHERE source <> 'caa'")).first()[0]  # later years are the CAA's alone
    sort = (request.args.getlist("sort") or [""])[-1]  # the form keeps the current sort; a heading's button adds the new one
    sort = sort if sort in sorts else "passengers"
    sql = datasette.config["databases"][DATABASE]["queries"][query]["sql"]
    from t100_globe import prose_count
    rows = [{**dict(r), **{f"{k}_text": prose_count(r[k]) for k in ("passengers", "flights", "freight")}}
            for r in (await db.execute(sql, {"year": year, "sort": sort, **params})).rows]
    return {"year": year, "years": years, "eurostat_last": eurostat_last, "sort": sort, "sorts": sorts, "rows": rows}


# the index's choices of how many airports to list
COUNTS = ("10", "25", "50")

# a list's sort carried as the measure of an airport's over-time page and the over-time matrix, as the US tables carry theirs
# (static/landing/src/table.js, airportHref and matrixSearch): passengers, the default, and destinations, which neither charts, carry nothing
SORT_MEASURES = {"flights": "deps", "freight": "freight"}
LIST_PATH = re.compile(r"^/airports/europe(/countries(/[a-z-]+)?)?/?$")


def list_sort(request):
    """The sort a list was asked for: the last one, as listing has it."""
    return (request.args.getlist("sort") or [""])[-1]


def measure_query(sort, n=None):
    """The query carrying a list's sort as a measure (and the index's count, unless the default 50) to an over-time page."""
    q = {"measure": SORT_MEASURES[sort]} if sort in SORT_MEASURES else {}
    if n in COUNTS and n != "50":
        q["n"] = n
    return f"?{urlencode(q)}" if q else ""


def list_query(year, sort, sorts):
    """The query of a link to another list in the same year, keeping the sort if that list ranks by it."""
    q = {"year": year, **({"sort": sort} if sort in sorts and sort != "passengers" else {})}
    return f"?{urlencode(q)}"


def carry_to_over_time(views, request):
    """On the European lists, the views line's Over time link with the list's sort as its measure, and the index's count."""
    if not LIST_PATH.match(request.path):
        return views
    n = request.args.get("n") if request.path.rstrip("/") == BASE else None
    query = measure_query(list_sort(request), n)
    over_time = f"{BASE}/over-time"
    return [{**v, "href": v["href"] + query} if v["href"] == over_time else v for v in views]


async def index_page(datasette, request):
    """Every reporting airport in a year, busiest first: the way into the European airports' pages; at
    /airports/europe/countries/<slug>, one country's."""
    database(datasette)
    slug = request.url_vars.get("slug")
    country = COUNTRIES.get(slug) if slug else None
    if slug and not country:
        raise NotFound(f"No European country {slug}")
    found = await listing(datasette, request, "europe_airports", INDEX_SORTS, {"country": country["code"] if country else ""})
    # how many rows: the top 50 of all Europe unless asked, as /airports shows; a country's page lists every one, the way to the small ones
    n = request.args.get("n", "")
    n = None if country else n if n in COUNTS else "50"
    if n:
        found["rows"] = found["rows"][:int(n)]
    steps = [("countries", f"{BASE}/countries"), (country["name"], None)] if country else []
    html = await datasette.render_template(
        "europe_airports.html",
        {**found, "crumbs": site_trail(datasette, ("airports", "/airports"), ("europe", BASE if country else None), *steps),
         "base": BASE, "action": f"{BASE}/countries/{slug}" if country else BASE, "country": country, "pax_floor": PAX_FLOOR,
         "country_slug": COUNTRY_SLUG, "n": n, "counts": COUNTS, "measure_query": measure_query(found["sort"]),
         "country_query": list_query(found["year"], found["sort"], INDEX_SORTS),
         "countries_query": list_query(found["year"], found["sort"], COUNTRY_SORTS)},
        request=request,
    )
    return Response.html(html)


def home_story(rows):
    """europe_airports rows (busiest first) -> the front page's sentence: the three busiest airports and how many countries
    report, with those countries' ISO numbers for the map; None without three to name."""
    if len(rows) < 3:
        return None
    from t100_globe import prose_count
    codes = {r["country_code"] for r in rows}
    return {"airports": [{"code": r["code"], "city": r["city"], "passengers": prose_count(r["passengers"]),
                          "tip": f"{r['name']}\n{r['code']}\n{r['city']}, {r['country']}"} for r in rows[:3]],
            "countries": len(codes),
            "reporting": sorted(c["iso_number"] for c in COUNTRIES.values() if c["code"] in codes)}


async def countries_page(datasette, request):
    """Eurostat's reporting countries in a year, busiest first, each leading to its airports."""
    database(datasette)
    found = await listing(datasette, request, "europe_countries", COUNTRY_SORTS, {})
    for r in found["rows"]:
        slug = COUNTRY_SLUG.get(r["country_code"])
        r.update({"slug": slug, "name": COUNTRIES[slug]["name"] if slug else r["country_code"]})
    html = await datasette.render_template(
        "europe_countries.html",
        {**found, "crumbs": trail(datasette, ("countries", None)), "base": BASE,
         "country_query": list_query(found["year"], found["sort"], INDEX_SORTS)},
        request=request,
    )
    return Response.html(html)


async def places(datasette, codes):
    """The airport_info rows of some codes, by code: for a route's heading and its links."""
    marks = ", ".join("?" for _ in codes)
    rows = await database(datasette).execute(
        f"SELECT code, icao, name, city, country, is_us, reporting FROM airport_info WHERE code IN ({marks})", list(codes))
    return {r["code"]: dict(r) for r in rows}


def place_tip(row, code):
    """A code's hover, as the T-100 headings have it: name, codes, then place."""
    if not row:
        return code
    where = ", ".join(x for x in (row["city"], row["country"]) if x)
    return "\n".join(x for x in (row["name"], f"{code} · {row['icao']}" if row["icao"] != code else code, where) if x)


def place_href(row, code, suffix=""):
    """Where an airport's own pages are, by the European pages' rule: here if it reports, T-100's if it's a US airport,
    else none (as static/common/source.js's airportHref)."""
    if row and row["reporting"]:
        return f"{BASE}/{code}{suffix}"
    if row and row["is_us"]:
        return f"/airports/{code}{suffix}"
    return None


async def route_page(datasette, request):
    """A route over time, or one year of it by month: the T-100 route page's template and script, from the origin's own
    report of the route. A route from an airport that doesn't report goes to the other end's page, the other way round."""
    origin = request.url_vars["origin"].upper()
    dest = request.url_vars["dest"].upper()
    year = request.url_vars.get("year") or ""
    if origin in FORMER or dest in FORMER:
        path = f"{BASE}/{FORMER.get(origin, origin)}/{FORMER.get(dest, dest)}{f'/{year}' if year else ''}"
        return Response.redirect(f"{path}?{request.query_string}" if request.query_string else path, status=302)
    db = database(datasette)
    info = await places(datasette, [origin, dest])
    has = "SELECT 1 FROM route_year WHERE airport = ? AND other = ? LIMIT 1"
    o, d = info.get(origin), info.get(dest)
    if not (o and d and o["reporting"] and (await db.execute(has, [o["icao"], d["icao"]])).first()):
        if o and d and d["reporting"] and (await db.execute(has, [d["icao"], o["icao"]])).first():
            dir = {"out": "in", "in": "out"}.get(parse_dir(request.args.get("dir")), "")
            q = urlencode([(k, v) for k, v in parse_qsl(request.query_string) if k != "dir"] + ([("dir", dir)] if dir else []))
            return Response.redirect(f"{BASE}/{dest}/{origin}{f'/{year}' if year else ''}{f'?{q}' if q else ''}", status=302)
        raise NotFound(f"No European route {origin}–{dest}")
    dir = parse_dir(request.args.get("dir"))
    span = await db.execute("SELECT MIN(year), MAX(year) FROM route_year WHERE airport = ? AND other = ?", [o["icao"], d["icao"]])
    first, last = span.first()
    marked = request.args.get("year", "")
    focus = year or (marked if marked.isdigit() and first <= int(marked) <= last else "")
    q = "&".join(f"{k}={v}" for k, v in (("dir", dir), ("year", focus)) if v)
    steps = [(origin, f"{BASE}/{origin}")]
    steps += [(dest, f"{BASE}/{origin}/{dest}?year={year}"), (year, None)] if year else [(dest, None)]

    def heading_href(code):  # a heading's code opens that airport's destinations, counted the same way, where it has pages
        h = place_href(info.get(code), code, "/destinations")
        return h and (f"{h}?{q}" if q else h)

    names = [", ".join(x for x in (info[c]["name"] or c, info[c]["city"]) if x) for c in (origin, dest)]
    html = await datasette.render_template(
        "route.html",
        {"origin": origin, "dest": dest, "year": year, "min_year": first, "max_year": last, "view": "",
         "crumbs": trail(datasette, *steps), "dir": dir, "heading": route_heading(origin, dest, dir),
         "count_word": route_count_word(dir),
         "heading_codes": [{"code": c, "href": heading_href(c), "tip": place_tip(info.get(c), c)}
                           for c in ((dest, origin) if dir == "in" else (origin, dest))],
         "heading_arrow": "→" if dir else "↔",
         "origin_abbr": origin,
         "other_way": route_heading(dest, origin, dir) if dir else "",
         "dir_choices": DIRECTION_CHOICES_ROUTE(origin, dest),
         "label": {"": "{0} ↔ {1}", "out": "{0} → {1}", "in": "{1} → {0}"}[dir].format(*names),
         "europe": {"database": DATABASE, "base": BASE, "pax_floor": PAX_FLOOR, "uk": o["icao"].startswith("EG"),
                    "inherits": [{**INHERITED[c], "successor": c} for c in (origin, dest) if c in INHERITED],
                    "combined": [combined(c) for c in (origin, dest) if c in COMBINED],
                    "caa_years": await caa_route_years(datasette, o["icao"], d["icao"]),
                    "on_board_years": await on_board_route_years(datasette, o["icao"], d["icao"]),
                    "reverse_href": f"{BASE}/{dest}/{origin}" if d["reporting"] else None}},
        request=request,
    )
    return Response.html(html)


async def caa_route_years(datasette, a, b):
    """The years a route's figures are the CAA's alone, as runs (caa_years for one route)."""
    rows = await database(datasette).execute(
        "SELECT year FROM route_year WHERE airport = ? AND other = ? AND source = 'caa' ORDER BY year", [a, b])
    return runs([r[0] for r in rows])
