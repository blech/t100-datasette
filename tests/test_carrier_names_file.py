import csv
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def names():
    return list(csv.DictReader(open(DATA / "carrier_names.csv", newline="", encoding="utf-8")))


def groups():
    return list(csv.DictReader(open(DATA / "carrier_groups.csv", newline="", encoding="utf-8")))


def test_every_row_has_an_id_and_a_name_and_a_known_source():
    rows = names()
    assert rows
    assert all(r["airline_id"] and r["name"] for r in rows)
    assert {r["source"] for r in rows} <= {"curated", "generated"}


def test_the_ids_are_unique():
    ids = Counter(r["airline_id"] for r in names())
    assert [i for i, n in ids.items() if n > 1] == []


def test_every_airline_in_a_group_has_a_name():
    named = {r["airline_id"] for r in names()}
    assert [g["airline_id"] for g in groups() if g["airline_id"] not in named] == []


def test_no_two_airlines_share_a_name_unless_they_are_in_one_group():
    group_of = {g["airline_id"]: g["group_id"] for g in groups()}
    by_name = {}
    for r in names():
        by_name.setdefault(r["name"], []).append(r["airline_id"])
    clashes = {n: ids for n, ids in by_name.items()
               if len(ids) > 1 and len({group_of.get(i, i) for i in ids}) > 1}
    assert clashes == {}


def test_a_few_names_are_as_people_know_them():
    by_id = {r["airline_id"]: r for r in names()}
    assert by_id["21351"]["name"] == "Volaris"
    assert "ExpressJet" in by_id["20374"]["name"] and "ExpressJet" in by_id["20366"]["name"]
    assert not any(w in by_id["20374"]["name"] for w in ("Inc", "dba"))
    cape = [r for r in by_id.values() if "Cape Air" in r["name"]]
    assert cape and not any("dba" in r["name"].lower() or "Inc" in r["name"] for r in cape)


def test_every_row_of_a_group_agrees_on_its_name_includes_and_kind():
    from build_database import group_problems
    assert group_problems(groups()) == []


def test_group_problems_names_a_group_whose_rows_disagree():
    from build_database import group_problems
    rows = [dict(airline_id="1", group_id="g", group_name="G", includes="X", kind="merger"),
            dict(airline_id="2", group_id="g", group_name="G", includes="", kind="merger"),
            dict(airline_id="3", group_id="h", group_name="H", includes="", kind="takeover")]
    problems = group_problems(rows)
    assert len(problems) == 2 and "group g" in problems[0] and "takeover" in problems[1]
