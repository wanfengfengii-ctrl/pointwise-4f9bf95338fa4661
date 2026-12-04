from dataclasses import dataclass

from desk.history import EditHead, read_effective_head
from handoff.progress import read_wall_handoff_status
from wall.cells import CanvasCell
from wall.outline import ordered_drawable_cells


@dataclass(frozen=True)
class ProofCell:
    cell: CanvasCell
    desk: str
    head: EditHead | None

    def as_dict(self):
        return {
            'cell': self.cell.name, 'row': self.cell.row, 'col': self.cell.col, 'desk': self.desk,
            'rgb': list(self.head.rgb) if self.head else None,
            'origin': self.head.origin.as_dict() if self.head else None,
        }


@dataclass(frozen=True)
class AssembledWall:
    cells: tuple[ProofCell, ...]
    pending: tuple[str, ...]


def assemble_wall(canvas, source, target):
    status = read_wall_handoff_status(source, target, canvas.name)
    cells = []
    for cell in ordered_drawable_cells(canvas):
        transferred = cell.name in status.recipient_cells
        db, desk = (target, 'yi') if transferred else (source, 'jia')
        cells.append(ProofCell(cell, desk, read_effective_head(db, canvas.name, cell.name)))
    return AssembledWall(tuple(cells), status.pending)
