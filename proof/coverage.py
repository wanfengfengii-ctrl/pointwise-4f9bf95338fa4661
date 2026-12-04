from dataclasses import dataclass

from palette.contrast import rgb_sum_difference
from wall.neighbors import adjacent_pairs


@dataclass(frozen=True)
class WallReview:
    missing: tuple[str, ...]
    pending: tuple[str, ...]
    edges: tuple[dict, ...]

    @property
    def complete(self):
        return not self.missing and not self.pending

    def as_dict(self):
        return {'missing': list(self.missing), 'pending': list(self.pending), 'edges': list(self.edges)}


def review_coverage(canvas, wall):
    heads = {row.cell.name: row.head for row in wall.cells}
    missing = tuple(name for name, head in heads.items() if head is None)
    edges = []
    for left, right in adjacent_pairs(canvas):
        a, b = heads[left.name], heads[right.name]
        difference = None if a is None or b is None else rgb_sum_difference(a.rgb, b.rgb)
        edges.append({'cells': [left.name, right.name], 'difference': difference})
    return WallReview(missing, wall.pending, tuple(edges))
