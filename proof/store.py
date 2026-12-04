import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass


@dataclass(frozen=True)
class ProofSnapshot:
    number: str
    wall: str
    cells: list[dict]
    edges: list[dict]

    def as_dict(self):
        return {'number': self.number, 'wall': self.wall, 'cells': self.cells, 'edges': self.edges}


def initialize_proof_store(path, fingerprint):
    with closing(sqlite3.connect(path, timeout=3)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS workspace ('
                   'singleton INTEGER PRIMARY KEY CHECK (singleton = 1), '
                   'owner TEXT NOT NULL, fingerprint TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS proofs (id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
        with db:
            db.execute("INSERT OR IGNORE INTO workspace VALUES (1, 'proof', ?)", (fingerprint,))
            current = db.execute('SELECT owner, fingerprint FROM workspace WHERE singleton = 1').fetchone()
            if current != ('proof', fingerprint):
                raise ValueError('定稿工作目录配置冲突')


def insert_proof(path, wall, cells, edges):
    body = json.dumps({'wall': wall, 'cells': cells, 'edges': edges}, ensure_ascii=False)
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        cursor = db.execute('INSERT INTO proofs (body) VALUES (?)', (body,))
        number = f'P{cursor.lastrowid}'
    return ProofSnapshot(number, wall, cells, edges)


def find_proof(path, number):
    if not isinstance(number, str) or not number.startswith('P'):
        return None
    digits = number[1:]
    if not digits.isascii() or not digits.isdecimal() or len(digits) > 19:
        return None
    row_id = int(digits)
    if number != f'P{row_id}' or not 1 <= row_id <= 2**63 - 1:
        return None
    with closing(sqlite3.connect(path, timeout=3)) as db:
        row = db.execute('SELECT body FROM proofs WHERE id = ?', (row_id,)).fetchone()
    return None if row is None else ProofSnapshot(number, **json.loads(row[0]))
