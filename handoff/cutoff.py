from dataclasses import dataclass

from desk.edits import close_cell_for_handoff
from desk.history import read_effective_head
from handoff.materials import HandoffConflict, HandoffPiece, decode_piece, encode_piece


@dataclass(frozen=True)
class CutoffRecord:
    order: str
    cell: str
    material: str


def read_cutoff(db, order, cell):
    row = db.execute('SELECT body FROM cutoffs WHERE order_id = ? AND cell = ?', (order, cell)).fetchone()
    return None if row is None else CutoffRecord(order, cell, row['body'])


def stop_cell(db, scope, cell):
    # The caller holds the same write transaction used by ordinary edits.
    if not isinstance(cell, str) or cell not in scope.cells:
        raise HandoffConflict('墙格超出该单范围')
    prior = read_cutoff(db, scope.order, cell)
    if prior is not None:
        return decode_piece(prior.material)
    base = read_effective_head(db, scope.wall, cell)
    close_cell_for_handoff(db, scope.wall, cell)
    piece = HandoffPiece(scope, cell, 'cutoff', base)
    db.execute('INSERT INTO cutoffs VALUES (?, ?, ?)', (scope.order, cell, encode_piece(piece)))
    return piece
