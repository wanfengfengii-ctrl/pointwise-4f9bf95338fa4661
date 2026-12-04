from dataclasses import dataclass


@dataclass(frozen=True)
class NeighborContrast:
    cell: str
    difference: int | None

    def as_dict(self):
        return {'cell': self.cell, 'difference': self.difference}


def rgb_sum_difference(first, second):
    return abs(sum(first) - sum(second))


def compare_neighbors(candidate, neighbors):
    return tuple(
        NeighborContrast(name, None if rgb is None else rgb_sum_difference(candidate, rgb))
        for name, rgb in neighbors
    )
