"""Copy Pawstock's local SQLite records into an empty MySQL database."""
import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from database import connect, create_tables, setup_lock

# Foreign key parents precede their children. Users sign in again after migration.
TABLES = ('roles', 'permissions', 'users', 'role_permissions', 'categories', 'products', 'customers')


def migrate(source):
    uri = source.resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as old:
        old.execute('BEGIN')
        data = {table: old.execute(f'SELECT * FROM {table}').fetchall() for table in TABLES}
    if not data['roles']:
        raise ValueError('Database SQLite sumber belum berisi peran Pawstock.')
    with closing(connect()) as db, setup_lock(db):
        create_tables(db)
        with db:
            if any(db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone() for table in (*TABLES, 'sessions')):
                raise ValueError('Database MySQL tujuan sudah berisi data. Pilih database tujuan yang kosong.')
            for table, rows in data.items():
                if rows:
                    marks = ', '.join('%s' for _ in rows[0])
                    db.executemany(f'INSERT INTO {table} VALUES ({marks})', rows)
    return {table: len(rows) for table, rows in data.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    for table, count in migrate(args.source).items():
        print(f'{table}: {count}')
