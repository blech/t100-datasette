#!/bin/sh
# Check that a deployed copy of the site is up and locked down. Usage: scripts/smoke_check.sh [base-url]
# Retries the first request for a while, because a stopped Fly machine takes a few seconds to wake.
BASE="${1:-https://blech-datasette-t100.fly.dev}"
failed=0

check() {  # check <expected status> <path> [text the body must contain]
  # as a browser that has been on the site would ask: the data pages are refused without the cookie its pages set
  status=$(curl -s -o /tmp/smoke_body -w "%{http_code}" -H "Cookie: ${cookie-t100_js=1}" --retry 8 --retry-delay 5 --retry-all-errors --max-time 30 "$BASE$2")
  if [ "$status" != "$1" ]; then
    echo "FAIL $2: expected $1, got $status"; failed=1; return
  fi
  if [ -n "$3" ] && ! grep -q "$3" /tmp/smoke_body; then
    echo "FAIL $2: body does not contain $3"; failed=1; return
  fi
  echo "ok   $2 ($1)"
}

check 200 /                                                         "usa-map"
check 200 /airports                                                 "Busiest"
check 200 /airports/globe                                           "id=\"arcs\""  # the Lines menu: the bundle renames the script
check 200 /airports/over-time                                       "data-kind=\"airports\""
check 200 /airports/movers                                          "Risers and fallers"
check 200 /airports/SFO                                             "size-chart"
check 200 /airports/SFO/destinations                                "matrix"
check 200 /airports/SFO/distances                                   "distance-chart"
check 200 /airports/distances                                       "distance-chart"
check 200 "/airports/distances?year=1995"                            "distance-year\">1995"
check 200 /airports/SFO/changes                                     "change-table"
check 301 "/airports/SFO?n=50"
check 200 /airports/SFO/globe                                       "data-origin"
check 200 /airports/SFO/LHR/2019                                    "route-chart"
check 200 /airports/SFO/LHR/2019/table                              "route-table"
check 200 /airlines/delta/changes                                   "change-table"
check 301 /aircraft/table
check 200 /-/derived                                              '"ok": true'
check 200 /about                                                   "Known gaps"
check 200 /aircraft                                                "aircraft-table"
check 200 /aircraft/over-time                                     "matrix-kind"
check 200 /aircraft/groups                                          "engine-chart"
check 301 /aircraft/engines
check 200 /aircraft/makers                                          "maker-chart"
check 200 /aircraft/boeing-737                                      "family-chart"
check 200 /aircraft/boeing-737/boeing-737-800                        "aircraft_detail"
check 404 /aircraft/boeing-737/no-such-plane
check 404 /aircraft/no-such-plane
check 200 /airlines                                                 "airline-table"
check 200 /airlines/over-time                                       "matrix-kind"
check 200 /airlines/mergers                                        "passenger-chart"
check 301 "/airlines?scale=busiest"
check 200 /airlines/delta                                          "size-chart"
check 200 /airlines/delta/routes                                   "matrix"
check 200 /airlines/delta/routes                                   "/static/dist/charts/rollup-"  # the bundled script, not the source module
check 200 /airlines/delta/aircraft                                 'data-kind="fleet"'
check 200 /airlines/delta/globe                                    'id="globe"'
check 404 /airlines/no-such-airline
check 301 /carriers
check 301 /carriers/delta
check 301 /routes/SFO
check 301 /globe
check 301 /globe/SFO
check 301 "/?year=2019"
check 301 /route/SFO/LHR/2019
check 200 "/t100/airports.json?_shape=objects"                  '"Raleigh/Durham, NC"'
check 200 "/t100/airport_labels.json?_shape=objects"            '"Raleigh/Durham, NC"'
check 200 "/t100/top_airports.json?year=2025&_shape=objects"        '"ATL"'
check 200 "/t100/routes_by_year.json?origin=SFO&_shape=objects"     '"LAX"'
check 200 "/t100/route.json?origin=SFO&dest=LHR&_shape=objects"     '"carrier"'
check 200 "/t100/family_by_year.json?_shape=objects"                '"Boeing 737"'
check 200 "/t100/carrier_group_by_year.json?_shape=objects"         '"group_name": "Delta"'
check 200 "/t100/engines_by_year.json?_shape=objects"               '"distance_band"'
check 200 "/t100/carrier_concentration.json?_shape=objects"         '"top4"'
check 200 "/t100/top_carrier_history.json?year=2025&_shape=objects"  '"Southwest Airlines"'
check 200 "/t100/busiest_routes_year.json?year=2025&n=50&service=&_shape=objects"  '"LAX"'
check 200 "/t100/airport_movers.json?measure=destinations&from_year=1990&to_year=2025&min_value=10&_shape=objects"  '"vs_median"'  # the slowest query: all 36 years' routes, under the 5 second limit
check 200 "/t100/busiest_airports.json?year=2025&_shape=objects"    '"ATL"'
check 200 "/t100/family_detail.json?family=Boeing+737&_shape=objects" '"737 NG"'
check 200 "/t100/family_aircraft.json?family=Boeing+737&_shape=objects"   '"Boeing 737-800"'
check 200 "/t100/aircraft_detail.json?aircraft=614&_shape=objects"      '"passenger"'
check 200 "/t100/family_airlines.json?family=Boeing+747&year=2021&sort=freight&_shape=objects"  '"group_name"'
check 200 "/t100/aircraft_by_year.json?_size=1&_shape=objects"           '"aircraft_name"'
check 200 "/t100/type_table.json?year=2019&_shape=objects"          '"Boeing 737'
check 200 "/t100/maker_by_year.json?_shape=objects"                 '"maker": "Boeing"'
check 404 /airports/SFO/LH
check 404 /airports/ZZZ
check 404 /airports/SFO/ZZZ
check 200 "/t100/airline_list.json?_shape=objects"                  '"name": "Delta"'
check 200 "/t100/carrier_route_counts.json?group=delta&airline=&min=12&_shape=objects" '"pairs"'
check 200 "/t100/carrier_aircraft_by_year.json?group=alaska&airline=21171&_shape=objects" '"aircraft_name"'
# the European airports (t_avia.db on the volume beside t100.db)
check 200 /                                                         "europe-map-box"
check 200 /airports/europe                                          "index-form"
check 200 "/airports/europe?sort=freight&year=2019"                 'data-sort="freight" aria-sort="descending"'
check 200 /airports/europe/LHR                                      "europe-note"
check 200 /airports/europe/LHR/destinations                         'data-database="t_avia"'
check 200 /airports/europe/FRA/globe                                "data-origin"
check 200 /airports/europe/AMS/DXB/2019                             "route-chart"
check 200 /airports/europe/over-time                                "europe-coverage-note"
check 200 /airports/europe/routes                                   'data-kind="toproutes"'
check 200 /airports/europe/distances                                "distance-chart"
check 200 /airports/europe/globe                                    "id=\"arcs\""
check 200 /airports/europe/countries                                "France"
check 200 /airports/europe/countries/france                         "CDG"
check 404 /airports/europe/countries/narnia
check 302 /airports/europe/SXF
check 404 /airports/europe/ZZZZ
check 302 /airports/OUL                                             # Oulu: not in T-100, so on to its European pages
check 200 "/t_avia/routes_by_year.json?origin=LHR&_shape=objects"   '"JFK"'
check 200 "/t_avia/europe_airports.json?year=2024&sort=&_shape=objects" '"IST"'
check 200 "/t_avia/top_routes_by_year.json?year=2019&_shape=objects"  '"LHR"'
# the header search (plugins/t100_search.py): T-100's index, and t_avia.db's beside it
check 200 "/-/search.json?t1=lhr&t2=&t3="                            '"/airports/LHR"'
check 200 "/-/search.json?t1=lhr&t2=&t3="                            '"/airports/europe/LHR"'
check 200 "/-/search.json?t1=france&t2=&t3="                         '"/airports/europe/countries/france"'
check 403 "/t_avia/route_month.json?_next=5"
check 403 "/t_avia/-/query.json?sql=select+1"
check 403 /t_avia.db
check 403 "/t100/-/query.json?sql=select+1"
check 403 /t100.db
check 200 /about                                                   "t100_js=1"
cookie="" check 403 "/t100/routes_by_year.json?origin=SFO"
cookie="" check 403 "/t100/route?origin=SFO&dest=LHR"
cookie="" check 403 "/airports/cities/30397/30194?a=ATL"

exit $failed
