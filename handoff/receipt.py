import json
from dataclasses import dataclass

from desk.history import dump_json


@dataclass(frozen=True)
class TakeoverReceipt:
    number: str
    order: str
    wall: str
    source: str
    target: str
    cells: tuple[str, ...]
    bases: dict

    def as_dict(self):
        return {
            'number': self.number, 'order': self.order, 'wall': self.wall,
            'source': self.source, 'target': self.target, 'cells': list(self.cells), 'bases': self.bases,
        }


def create_receipt(db, scope, pieces):
    bases = {cell: pieces[cell].as_dict()['base'] for cell in scope.cells}
    receipt = TakeoverReceipt(f'{scope.target}-{scope.order}', scope.order, scope.wall,
                              scope.source, scope.target, scope.cells, bases)
    db.execute('INSERT INTO receipts VALUES (?, ?)', (scope.order, dump_json(receipt.as_dict())))
    return receipt


def read_receipt(db, order):
    row = db.execute('SELECT body FROM receipts WHERE order_id = ?', (order,)).fetchone()
    if row is None:
        return None
    value = json.loads(row['body'])
    value['cells'] = tuple(value['cells'])
    return TakeoverReceipt(**value)
