from dataclasses import dataclass

from handoff.cutoff import read_cutoff
from handoff.intake import list_intakes, read_intake, read_piece_bodies
from handoff.issue import list_source_orders
from handoff.materials import HandoffNotFound, HandoffScope
from handoff.receipt import TakeoverReceipt, read_receipt


@dataclass(frozen=True)
class HandoffProgress:
    scope: HandoffScope
    received: tuple[str, ...]
    missing: tuple[str, ...]
    receipt: TakeoverReceipt | None

    def as_dict(self):
        return {
            'scope': self.scope.as_dict(), 'received': list(self.received), 'missing': list(self.missing),
            'status': 'taken_over' if self.receipt else 'pending',
            'receipt': self.receipt.as_dict() if self.receipt else None,
        }


def read_handoff_progress(db, order):
    scope = read_intake(db, order)
    if scope is None:
        raise HandoffNotFound('本台未收此交班单')
    received = read_piece_bodies(db, order)
    return HandoffProgress(scope, tuple(cell for cell in scope.cells if cell in received),
                           tuple(cell for cell in scope.cells if cell not in received), read_receipt(db, order))


@dataclass(frozen=True)
class WallHandoffStatus:
    recipient_cells: frozenset[str]
    pending: tuple[str, ...]


def _matches_cutoffs(source, target, scope):
    received = read_piece_bodies(target, scope.order)
    for cell in scope.cells:
        cutoff = read_cutoff(source, scope.order, cell)
        if cutoff is None or received.get(cell) != cutoff.material:
            return False
    return True


def read_wall_handoff_status(source, target, wall):
    declared = {scope.order: scope for scope in list_source_orders(source, wall)}
    received = {scope.order: scope for scope in list_intakes(target, wall)}
    pending = []
    recipient_cells = set()
    for order in sorted(declared.keys() | received.keys()):
        scope = declared.get(order)
        if (scope is None or scope != received.get(order) or read_receipt(target, order) is None
                or not _matches_cutoffs(source, target, scope)):
            pending.append(order)
        else:
            recipient_cells.update(scope.cells)
    return WallHandoffStatus(frozenset(recipient_cells), tuple(pending))
