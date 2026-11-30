import importlib.util
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_script():
    spec = importlib.util.spec_from_file_location("build_carrier_logos", ROOT / "scripts" / "build_carrier_logos.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_missing_soaring_symbols_checkout_leaves_icons_alone(tmp_path, monkeypatch):
    script = load_script()
    icons = tmp_path / "soaring-symbols"
    icons.mkdir()
    (icons / "DAL.svg").write_text("<svg/>")
    (tmp_path / "airlines.dat").write_text("")
    (tmp_path / "wiki.tsv").write_text("")
    (tmp_path / "overrides.csv").write_text("unique_carrier_key,airline_id,pax_rank,pax_millions,bts_name,override_name,override_icao,icon_file,status,notes\n")
    for name, value in dict(DAT=tmp_path / "airlines.dat", WIKI=tmp_path / "wiki.tsv", OVERRIDES=tmp_path / "overrides.csv",
                            LOGOS=tmp_path / "none", CUSTOM=tmp_path / "none2", SS_DIR=icons, SOARING=tmp_path / "missing").items():
        monkeypatch.setattr(script, name, value)
    db = tmp_path / "t.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE carriers (airline_id TEXT, unique_carrier TEXT, name TEXT)")
    conn.execute("INSERT INTO carriers VALUES ('1', 'ZZ', 'Zed Air')")
    conn.execute("CREATE TABLE carrier_group_year (airline_id TEXT, passengers INTEGER)")
    conn.commit()
    conn.close()
    script.main(db)
    assert (icons / "DAL.svg").exists()
