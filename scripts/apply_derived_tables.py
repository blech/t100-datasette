"""Replace derived tables in a database with the copies in another SQLite file.

    python3 scripts/apply_derived_tables.py UPDATE.db TARGET.db [--dry-run]

Each table in UPDATE.db (with its indexes) replaces the same table in TARGET.db inside one
transaction, so a failure leaves TARGET.db as it was. Stdlib only, so it runs on the Fly machine.
Stop the app first (or run it against a copy): Datasette holds an immutable database open.
"""
import sqlite3
import sys


def apply(update_path, target_path, dry_run=False):
    conn = sqlite3.connect(target_path, isolation_level=None)
    conn.execute("ATTACH ? AS u", (update_path,))
    tables = [r[0] for r in conn.execute("SELECT name FROM u.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    conn.execute("BEGIN IMMEDIATE")
    try:
        for t in tables:
            sql = conn.execute("SELECT sql FROM u.sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()[0]
            indexes = [r[0] for r in conn.execute("SELECT sql FROM u.sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL", (t,))]
            conn.execute(f'DROP TABLE IF EXISTS main."{t}"')
            conn.execute(sql)
            conn.execute(f'INSERT INTO main."{t}" SELECT * FROM u."{t}"')
            for index_sql in indexes:
                conn.execute(index_sql)
            print(t, conn.execute(f'SELECT COUNT(*) FROM main."{t}"').fetchone()[0], "rows")
        conn.execute("ROLLBACK" if dry_run else "COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    print("dry run: nothing changed" if dry_run else "done")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        sys.exit(__doc__)
    apply(args[0], args[1], dry_run="--dry-run" in sys.argv)
