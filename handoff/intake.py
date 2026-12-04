import json

from desk.edits import install_handoff_base
from desk.history import dump_json
from desk.local_store import desk_transaction
from handoff.materials import HandoffConflict, HandoffScope, decode_piece, encode_piece
from handoff.receipt import create_receipt, read_receipt
from wall.layout import require_canvas


def read_intake(db, order):
    row = db.execute('SELECT piece_scope FROM intake_orders WHERE id = ?', (order,)).fetchone()
    return None if row is None else HandoffScope.from_dict(json.loads(row['piece_scope']))


def list_intakes(db, wall):
    rows = db.execute('SELECT piece_scope FROM intake_orders WHERE wall = ? ORDER BY id', (wall,))
    return tuple(HandoffScope.from_dict(json.loads(row['piece_scope'])) for row in rows)


def read_piece_bodies(db, order):
    rows = db.execute('SELECT cell, body FROM received_pieces WHERE order_id = ?', (order,))
    return {row['cell']: row['body'] for row in rows}


def _register_scope(db, scope):
    existing = read_intake(db, scope.order)
    if existing is not None:
        if existing != scope:
            raise HandoffConflict('来件与已有交班范围矛盾')
        return
    for cell in scope.cells:
        occupied = db.execute('SELECT order_id FROM intake_cells WHERE wall = ? AND cell = ?',
                              (scope.wall, cell)).fetchone()
        if occupied is not None:
            raise HandoffConflict('所选墙格属于另一张实收单')
    db.execute('INSERT INTO intake_orders VALUES (?, ?, ?)', (scope.order, scope.wall, dump_json(scope.as_dict())))
    db.executemany('INSERT INTO intake_cells VALUES (?, ?, ?)',
                   ((scope.wall, cell, scope.order) for cell in scope.cells))


def receive_piece(db, desk, canvases, material, *, expected_order=None):
    piece = decode_piece(material)
    scope = piece.scope
    if piece.kind != 'cutoff':
        raise ValueError('预览不能作为正式来件')
    if scope.target != desk:
        raise ValueError('来件目标台与本台不符')
    if expected_order is not None and expected_order != scope.order:
        raise HandoffConflict('来件交班号与办理单不符')
    canvas = require_canvas(canvases, scope.wall)
    for cell in scope.cells:
        canvas.cells.require_drawable(cell)
    body = encode_piece(piece)
    with desk_transaction(db, write=True):
        _register_scope(db, scope)
        received = read_piece_bodies(db, scope.order)
        prior = received.get(piece.cell)
        if prior is not None:
            if prior != body:
                raise HandoffConflict('同格来件与原实收矛盾')
            return read_receipt(db, scope.order)
        db.execute('INSERT INTO received_pieces VALUES (?, ?, ?)', (scope.order, piece.cell, body))
        received[piece.cell] = body
        if set(received) != set(scope.cells):
            return None
        pieces = {cell: decode_piece(received[cell]) for cell in scope.cells}
        for cell, material in pieces.items():
            install_handoff_base(db, scope.wall, cell, material.base)
        return create_receipt(db, scope, pieces)
