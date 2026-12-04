from dataclasses import dataclass

from palette.contrast import NeighborContrast, compare_neighbors
from palette.mix import mix_recipe
from palette.recipes import parse_recipe
from wall.neighbors import edge_neighbors


@dataclass(frozen=True)
class PreviewResult:
    wall: str
    cell: str
    rgb: tuple[int, int, int]
    neighbors: tuple[NeighborContrast, ...]

    def as_dict(self):
        return {
            'wall': self.wall,
            'cell': self.cell,
            'rgb': list(self.rgb),
            'neighbors': [item.as_dict() for item in self.neighbors],
        }


def preview_recipe(canvas, name, parts, swatches, read_color):
    cell = canvas.cells.require_drawable(name)
    candidate = mix_recipe(parse_recipe(parts, swatches), swatches)
    colors = ((other.name, read_color(other.name)) for other in edge_neighbors(canvas, cell))
    return PreviewResult(canvas.name, cell.name, candidate, compare_neighbors(candidate, colors))
