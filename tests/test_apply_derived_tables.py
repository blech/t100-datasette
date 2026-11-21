import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from apply_derived_tables import apply


def make(path, sql):
    conn = sqlite3.connect(path)
    conn.executescript(sql)
    conn.commit()
    conn.close()


def test_a_table_is_replaced_with_its_indexes_and_other_tables_are_left_alone(tmp_path):
    make(tmp_path / "u.db", "CREATE TABLE t (a, b); CREATE INDEX t_b ON t (b); INSERT INTO t VALUES (1, 'new');")
    make(tmp_path / "t.db", "CREATE TABLE t (a); INSERT INTO t VALUES (9); CREATE TABLE keep (x); INSERT INTO keep VALUES (5);")
    apply(str(tmp_path / "u.db"), str(tmp_path / "t.db"))
    conn = sqlite3.connect(tmp_path / "t.db")
    assert conn.execute("SELECT a, b FROM t").fetchall() == [(1, "new")]
    assert conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'").fetchall() == [("t_b",)]
    assert conn.execute("SELECT x FROM keep").fetchall() == [(5,)]


def test_a_dry_run_changes_nothing(tmp_path):
    make(tmp_path / "u.db", "CREATE TABLE t (a, b); INSERT INTO t VALUES (1, 2); CREATE TABLE s (a); INSERT INTO s VALUES (1);")
    make(tmp_path / "t.db", "CREATE TABLE t (a); INSERT INTO t VALUES (9);")
    apply(str(tmp_path / "u.db"), str(tmp_path / "t.db"), dry_run=True)
    assert sqlite3.connect(tmp_path / "t.db").execute("SELECT * FROM t").fetchall() == [(9,)]
