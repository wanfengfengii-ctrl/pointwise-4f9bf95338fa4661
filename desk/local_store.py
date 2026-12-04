import sqlite3
from contextlib import closing, contextmanager

from wall.outline import ordered_drawable_cells


class ConfigurationConflict(ValueError):
    pass


SCHEMA = '''
CREATE TABLE IF NOT EXISTS workspace (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    owner TEXT NOT NULL,
    fingerprint TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS desk_session (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    secret TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cell_access (
    wall TEXT NOT NULL, cell TEXT NOT NULL,
    writable INTEGER NOT NULL CHECK (writable IN (0, 1)),
    PRIMARY KEY (wall, cell)
);
CREATE TABLE IF NOT EXISTS cell_heads (
    wall TEXT NOT NULL, cell TEXT NOT NULL, body TEXT,
    PRIMARY KEY (wall, cell)
);
CREATE TABLE IF NOT EXISTS edits (
    id INTEGER PRIMARY KEY, wall TEXT NOT NULL, cell TEXT NOT NULL,
    rgb TEXT NOT NULL, recipe TEXT NOT NULL, parent TEXT
);
CREATE INDEX IF NOT EXISTS edits_for_cell ON edits (wall, cell, id);
CREATE TABLE IF NOT EXISTS source_orders (
    id TEXT PRIMARY KEY, wall TEXT NOT NULL, piece_scope TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS source_cells (
    wall TEXT NOT NULL, cell TEXT NOT NULL, order_id TEXT NOT NULL REFERENCES source_orders (id),
    PRIMARY KEY (wall, cell)
);
CREATE TABLE IF NOT EXISTS cutoffs (
    order_id TEXT NOT NULL REFERENCES source_orders (id), cell TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (order_id, cell)
);
CREATE TABLE IF NOT EXISTS intake_orders (
    id TEXT PRIMARY KEY, wall TEXT NOT NULL, piece_scope TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intake_cells (
    wall TEXT NOT NULL, cell TEXT NOT NULL, order_id TEXT NOT NULL REFERENCES intake_orders (id),
    PRIMARY KEY (wall, cell)
);
CREATE TABLE IF NOT EXISTS received_pieces (
    order_id TEXT NOT NULL REFERENCES intake_orders (id), cell TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (order_id, cell)
);
CREATE TABLE IF NOT EXISTS receipts (
    order_id TEXT PRIMARY KEY REFERENCES intake_orders (id), body TEXT NOT NULL
);
'''


def open_desk_store(path):
    db = sqlite3.connect(path, timeout=3, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def desk_transaction(db, *, write=False):
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def check_configuration(path, owner, fingerprint):
    if not path.exists():
        return
    uri = path.resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'workspace'").fetchone()
        if table:
            current = db.execute('SELECT owner, fingerprint FROM workspace WHERE singleton = 1').fetchone()
            if current is not None and current != (owner, fingerprint):
                raise ConfigurationConflict(f'{owner} 的工作目录配置冲突')


def initialize_desk(path, desk, canvases, fingerprint):
    from secrets import token_hex

    with closing(open_desk_store(path)) as db:
        db.executescript(SCHEMA)
        with desk_transaction(db, write=True):
            present = db.execute('SELECT owner, fingerprint FROM workspace WHERE singleton = 1').fetchone()
            if present is not None:
                if tuple(present) != (desk, fingerprint):
                    raise ConfigurationConflict(f'{desk} 的工作目录配置冲突')
                return
            db.execute('INSERT INTO workspace VALUES (1, ?, ?)', (desk, fingerprint))
            db.execute('INSERT INTO desk_session VALUES (1, ?)', (token_hex(32),))
            db.executemany(
                'INSERT INTO cell_access VALUES (?, ?, ?)',
                ((canvas.name, cell.name, int(desk == 'jia'))
                 for canvas in canvases.values() for cell in ordered_drawable_cells(canvas)),
            )


def read_form_secret(db):
    return bytes.fromhex(db.execute('SELECT secret FROM desk_session WHERE singleton = 1').fetchone()[0])
