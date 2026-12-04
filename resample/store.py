import sqlite3
from contextlib import closing, contextmanager

from desk.history import dump_json


class ConfigurationConflict(ValueError):
    pass


ROUND_SCHEMA = '''
CREATE TABLE IF NOT EXISTS resample_rounds (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS resamples (
    id INTEGER PRIMARY KEY, round_id INTEGER NOT NULL UNIQUE REFERENCES resample_rounds (id), body TEXT NOT NULL);
'''


def initialize_resample_store(path, fingerprint):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS workspace ('
                   'singleton INTEGER PRIMARY KEY CHECK (singleton = 1), '
                   'owner TEXT NOT NULL, fingerprint TEXT NOT NULL)')
        for statement in ROUND_SCHEMA.strip().split(';'):
            if statement.strip():
                db.execute(statement)
        with db:
            db.execute("INSERT OR IGNORE INTO workspace VALUES (1, 'resample', ?)", (fingerprint,))
            current = db.execute('SELECT owner, fingerprint FROM workspace WHERE singleton = 1').fetchone()
            if current != ('resample', fingerprint):
                raise ConfigurationConflict('复样工作目录配置冲突')


def open_resample_store(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def resample_transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield db
        db.execute('COMMIT')
    except BaseException:
        db.execute('ROLLBACK')
        raise
