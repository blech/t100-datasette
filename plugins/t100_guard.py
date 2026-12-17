# plugins/t100_guard.py
"""Keep crawlers off the data pages, and keep the site up when they come anyway.

Everything under /t100/ and /t_avia/ (tables, rows, canned queries and their JSON and CSV), and a city pair's page narrowed by
a, b or year, is served only with the cookie an inline script on every page sets. A scraper walking those addresses was most
of the traffic in December 2026. It sent a Referer from the site, so headers don't tell it apart, but it never ran a script.
A browser arriving cold gets a link that sets the cookie as it's clicked. The server never sets the cookie itself.

Following "next page" links (`_next=`) and facet counts (`_facet=`) through millions of rows saturates the machine and
starves the site's own chart queries, and on the small rollup tables the combinations of facet values are an endless
supply of distinct URLs that keeps the machine awake all day (about 25,000 requests a day in October 2026).
From the site's pages, the first page of each table and every canned query still work.

Meta's AI and search crawlers are refused everywhere except /robots.txt, by User-Agent. facebookexternalhit is not one of
them: it fetches a page to draw the preview when someone shares a link.

Load is shed once MAX_IN_FLIGHT requests are being served (T100_MAX_IN_FLIGHT changes it, 0 turns it off): another waits up
to WAIT_SECONDS for one to finish, so a page's own burst of chart queries gets through, and then gets a 503. Datasette runs SQL on three threads, so without this a scraper's requests queue for minutes, faster than they
are served. Static files and /robots.txt don't count and are never refused. Route pages and an airport's destinations, changes
and globe pages are drawn from memory once t100_lookups is ready, so they don't wait for SQL and have a higher limit of their own.

Only the public server needs this: serve_public.sh sets T100_GUARD=1. A local `datasette .` leaves it off, so facets and paging work."""
import asyncio
import os
import re
import time
from html import escape
from urllib.parse import parse_qs, unquote

from datasette import hookimpl
from datasette.utils.asgi import Response


def ready(datasette):
    from t100_lookups import ready as lookups_ready  # imported late: it is loaded as a plugin of its own
    return lookups_ready(datasette)

TABLE = re.compile(r"^/(t100|t_avia)/[^/]+(\.json|\.csv)?$")  # a table or canned query, not a row page, in either database
EXPENSIVE = ("_next", "_facet")  # a parameter name starts with one of these
REFUSAL = "Deep paging and facet counts are turned off on the public site. Use the first page, or a route or airport page.\n"
DATA = ("/t100/", "/t_avia/")
CITY_PAIR = re.compile(r"^/airports/cities/[0-9]{5}/[0-9]{5}$")
NARROWING = {"a", "b", "year"}
COOKIE = "t100_js=1"
OFF_SITE = "This is served to browsers using the site. Open the address in a browser, with JavaScript and cookies on, to see it.\n"
OFF_SITE_PAGE = """<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<meta name="robots" content="noindex, nofollow"><title>Data</title>
<p>This is one of the data pages behind <a href="/">the site</a>. To keep crawlers off them, they open with a click, and need JavaScript and cookies.</p>
<p><a href="{href}" rel="nofollow" onclick="document.cookie = 't100_js=1; path=/; max-age=31536000; SameSite=Lax'">Show this data</a></p>
"""
BLOCKED_AGENTS = ("meta-externalagent", "meta-externalfetcher", "meta-webindexer", "FacebookBot")
BLOCKED = re.compile("|".join(map(re.escape, BLOCKED_AGENTS)), re.IGNORECASE)
BLOCKED_REFUSAL = "This crawler is not allowed on this site.\n"
ROBOTS = "".join(f"User-agent: {agent}\n" for agent in BLOCKED_AGENTS) + "Disallow: /\n\nUser-agent: *\nDisallow: /t100/\nDisallow: /t_avia/\n"


MAX_IN_FLIGHT = 6
WAIT_SECONDS = 2.0
MAX_IN_MEMORY = 30
CODE = "[A-Z0-9]{3,4}"
IN_MEMORY = re.compile(rf"^/airports/{CODE}/(destinations|changes|globe|{CODE}(/\d{{4}})?(/table)?)$")
UNLIMITED = ("/static/", "/-/static/", "/-/static-plugins/", "/robots.txt", "/favicon.ico")
BUSY = "The site is very busy at the moment. Please try again in a minute.\n"


def max_in_flight():
    return int(os.environ.get("T100_MAX_IN_FLIGHT") or MAX_IN_FLIGHT)


def is_blocked(scope):
    if scope["path"] == "/robots.txt":  # so they can read that they're not wanted
        return False
    agent = next((value for name, value in scope.get("headers", []) if name == b"user-agent"), b"")
    return bool(BLOCKED.search(agent.decode("latin-1")))


def header(scope, wanted):
    return next((value for name, value in scope.get("headers", []) if name == wanted), b"").decode("latin-1")


def has_cookie(scope):
    return COOKIE in (part.strip() for part in header(scope, b"cookie").split(";"))


def is_guarded(path, query_string):
    if path.startswith(DATA):
        return True
    return bool(CITY_PAIR.match(path)) and not NARROWING.isdisjoint(parse_qs(query_string, keep_blank_values=True))


def off_site_refusal(scope):
    """The response for a guarded request without the cookie, or None if the request may go on."""
    raw = scope.get("raw_path", b"").decode("latin-1").split("?")[0]
    path = unquote(raw) if raw else scope["path"]  # Datasette routes on the raw path, so /%74100/ is /t100/
    query = scope.get("query_string", b"").decode("latin-1")
    if not (is_guarded(path, query) or is_guarded(scope["path"], query)) or has_cookie(scope):
        return None
    headers = {"cache-control": "no-store"}
    if "text/html" in header(scope, b"accept") and not path.endswith((".json", ".csv")):
        href = (raw or scope["path"]) + (f"?{query}" if query else "")
        return Response.html(OFF_SITE_PAGE.format(href=escape(href)), status=403, headers=headers)
    return Response.text(OFF_SITE, status=403, headers=headers)


def is_expensive(path, query_string):
    if not TABLE.match(path):
        return False
    names = parse_qs(query_string, keep_blank_values=True)
    return any(name.startswith(EXPENSIVE) for name in names)


@hookimpl
def asgi_wrapper(datasette):
    def wrap(app):
        in_flight = {False: 0, True: 0}  # by whether the page is drawn from memory

        async def guard(scope, receive, send):
            if os.environ.get("T100_GUARD") and scope["type"] == "http" and is_blocked(scope):
                await Response.text(BLOCKED_REFUSAL, status=403).asgi_send(send)
                return
            if os.environ.get("T100_GUARD") and scope["type"] == "http" and is_expensive(scope["path"], scope.get("query_string", b"").decode("latin-1")):
                await Response.text(REFUSAL, status=403).asgi_send(send)
                return
            if os.environ.get("T100_GUARD") and scope["type"] == "http" and (refusal := off_site_refusal(scope)):
                await refusal.asgi_send(send)
                return
            limit = max_in_flight()
            in_memory = scope["type"] == "http" and bool(IN_MEMORY.match(scope["path"])) and ready(datasette) is not None
            if in_memory and limit:
                limit = MAX_IN_MEMORY
            if not (os.environ.get("T100_GUARD") and limit and scope["type"] == "http") or scope["path"].startswith(UNLIMITED):
                await app(scope, receive, send)
                return
            deadline = time.monotonic() + WAIT_SECONDS
            while in_flight[in_memory] >= limit and time.monotonic() < deadline:
                await asyncio.sleep(0.05)
            if in_flight[in_memory] >= limit:
                await Response.text(BUSY, status=503, headers={"retry-after": "30", "cache-control": "no-store"}).asgi_send(send)
                return
            in_flight[in_memory] += 1
            try:
                await app(scope, receive, send)
            finally:
                in_flight[in_memory] -= 1

        return guard

    return wrap


@hookimpl
def register_routes():
    async def robots(request):
        return Response.text(ROBOTS)

    return [(r"^/robots\.txt$", robots)]
