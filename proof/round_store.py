import json

from desk.history import dump_json


def _number(prefix, value):
    if not isinstance(value, str) or not value.startswith(prefix):
        return None
    digits = value[len(prefix):]
    if not digits.isascii() or not digits.isdecimal() or len(digits) > 19:
        return None
    row_id = int(digits)
    if value != f'{prefix}{row_id}' or not 1 <= row_id <= 2 ** 63 - 1:
        return None
    return row_id


def parse_round_number(value):
    return _number('R', value)


def parse_resample_number(value):
    return _number('S', value)


def insert_round(db, body):
    cursor = db.execute('INSERT INTO resample_rounds (body) VALUES (?)', (dump_json(body),))
    return f'R{cursor.lastrowid}'


def read_round(db, number):
    row_id = parse_round_number(number)
    if row_id is None:
        return None
    row = db.execute('SELECT body FROM resample_rounds WHERE id = ?', (row_id,)).fetchone()
    return None if row is None else (row_id, json.loads(row['body']))


def store_round(db, row_id, body):
    db.execute('UPDATE resample_rounds SET body = ? WHERE id = ?', (dump_json(body), row_id))


def rounds_for_proof(db, proof_number):
    numbers = []
    for row in db.execute('SELECT id, body FROM resample_rounds ORDER BY id'):
        if json.loads(row['body']).get('proof') == proof_number:
            numbers.append(f'R{row["id"]}')
    return numbers


def find_resample(db, number):
    row_id = parse_resample_number(number)
    if row_id is None:
        return None
    row = db.execute('SELECT body FROM resamples WHERE id = ?', (row_id,)).fetchone()
    if row is None:
        return None
    return {'number': f'S{row_id}', **json.loads(row['body'])}


def find_resample_for_round(db, round_id):
    row = db.execute('SELECT id, body FROM resamples WHERE round_id = ?', (round_id,)).fetchone()
    if row is None:
        return None
    return {'number': f'S{row["id"]}', **json.loads(row['body'])}


def insert_resample(db, round_id, body):
    cursor = db.execute('INSERT INTO resamples (round_id, body) VALUES (?, ?)', (round_id, dump_json(body)))
    return {'number': f'S{cursor.lastrowid}', **body}
