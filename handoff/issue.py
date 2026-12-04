import json

from desk.edits import read_edit_access
from desk.history import dump_json, read_effective_head
from desk.local_store import desk_transaction
from handoff.cutoff import stop_cell
from handoff.materials import HandoffConflict, HandoffNotFound, HandoffPiece, HandoffScope
from wall.cells import require_identifier


def _source_order(db, order):
    row = db.execute('SELECT piece_scope FROM source_orders WHERE id = ?', (order,)).fetchone()
    return None if row is None else HandoffScope.from_dict(json.loads(row['piece_scope']))


def list_source_orders(db, wall):
    rows = db.execute('SELECT piece_scope FROM source_orders WHERE wall = ? ORDER BY id', (wall,))
    return tuple(HandoffScope.from_dict(json.loads(row['piece_scope'])) for row in rows)


def declare_handoff(db, desk, canvas, order, target, cells):
    scope = HandoffScope.from_dict({
        'order': order, 'wall': canvas.name, 'source': desk, 'target': target, 'cells': cells,
    })
    for name in scope.cells:
        canvas.cells.require_drawable(name)
    with desk_transaction(db, write=True):
        existing = _source_order(db, scope.order)
        if existing is not None:
            if existing != scope:
                raise HandoffConflict('已有交班单的办理范围不同')
            return existing
        for name in scope.cells:
            reserved = db.execute(
                'SELECT order_id FROM source_cells WHERE wall = ? AND cell = ?', (canvas.name, name),
            ).fetchone()
            if reserved or not read_edit_access(db, canvas.name, name):
                raise HandoffConflict('所选墙格已办理其他交班或不归本台')
        db.execute('INSERT INTO source_orders VALUES (?, ?, ?)', (scope.order, scope.wall, dump_json(scope.as_dict())))
        db.executemany('INSERT INTO source_cells VALUES (?, ?, ?)',
                       ((scope.wall, name, scope.order) for name in scope.cells))
    return scope


def issue_handoff(db, desk, canvas, order, cell, *, preview=False):
    order = require_identifier(order)
    with desk_transaction(db, write=not preview):
        scope = _source_order(db, order)
        if scope is None or scope.wall != canvas.name or scope.source != desk:
            raise HandoffNotFound('本台本墙无此交班单')
        if not isinstance(cell, str) or cell not in scope.cells:
            raise HandoffConflict('墙格超出该单范围')
        if preview:
            return HandoffPiece(scope, cell, 'preview', read_effective_head(db, canvas.name, cell))
        return stop_cell(db, scope, cell)
