import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import mysql.connector
from mysql.connector import IntegrityError
from mysql.connector.constants import ClientFlag


@dataclass
class Result:
    rows: list
    rowcount: int

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class Database:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        with self.connection.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall() if cursor.with_rows else []
            return Result(rows, cursor.rowcount)

    def executemany(self, sql, rows):
        if rows:
            with self.connection.cursor() as cursor:
                cursor.executemany(sql, rows)

    def __enter__(self):
        self.connection.start_transaction()
        return self

    def __exit__(self, exc_type, exc, traceback):
        if exc_type is None:
            self.connection.commit()
        else:
            self.connection.rollback()

    def close(self):
        self.connection.close()


def connection_settings():
    return {
        'host': os.environ.get('PAWSTOCK_DB_HOST') or os.environ.get('TIDB_HOST'),
        'port': int(os.environ.get('PAWSTOCK_DB_PORT') or os.environ.get('TIDB_PORT') or '3306'),
        'user': os.environ.get('PAWSTOCK_DB_USER') or os.environ.get('TIDB_USER'),
        'password': os.environ.get('PAWSTOCK_DB_PASSWORD') or os.environ.get('TIDB_PASSWORD') or '',
        'database': os.environ.get('PAWSTOCK_DB_NAME') or os.environ.get('TIDB_DATABASE') or 'pawstock',
    }


def connect():
    settings = connection_settings()
    settings['host'] = settings['host'] or '127.0.0.1'
    settings['user'] = settings['user'] or 'root'
    return Database(mysql.connector.connect(
        **settings,
        charset='utf8mb4',
        collation='utf8mb4_unicode_ci',
        autocommit=True,
        client_flags=[ClientFlag.FOUND_ROWS],
        connection_timeout=5,
        ssl_verify_cert=os.environ.get('VERCEL') == '1',
        ssl_verify_identity=os.environ.get('VERCEL') == '1',
    ))


@contextmanager
def setup_lock(db):
    name = 'pawstock.setup.' + connection_settings()['database']
    if db.execute('SELECT GET_LOCK(%s, 10) AS acquired', (name,)).fetchone()['acquired'] != 1:
        raise RuntimeError('Pengaturan database Pawstock sedang digunakan.')
    try:
        yield
    finally:
        db.execute('SELECT RELEASE_LOCK(%s)', (name,))


def create_tables(db):
    schema = Path(__file__).with_name('schema.sql').read_text(encoding='utf-8')
    for statement in schema.split(';'):
        if statement.strip():
            db.execute(statement)
