import re
from dataclasses import dataclass


class CellNotFound(LookupError):
    pass


def require_identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', value):
        raise ValueError('墙号、格号或交班号格式无效')
    return value


@dataclass(frozen=True)
class CanvasCell:
    name: str
    row: int
    col: int
    drawable: bool = True

    @classmethod
    def from_config(cls, value):
        if not isinstance(value, dict) or not {'id', 'row', 'col'} <= value.keys():
            raise ValueError('格位需要格号及行列坐标')
        name = require_identifier(value['id'])
        row, col = value['row'], value['col']
        drawable = value.get('drawable', True)
        if any(type(coordinate) is not int or coordinate < 0 for coordinate in (row, col)):
            raise ValueError('行列坐标须为非负整数')
        if type(drawable) is not bool:
            raise ValueError('可绘标记须为布尔值')
        return cls(name, row, col, drawable)


class CellIndex:
    def __init__(self, cells):
        self.ordered = tuple(sorted(cells, key=lambda cell: (cell.row, cell.col)))
        self._names = {cell.name: cell for cell in self.ordered}
        self._coordinates = {(cell.row, cell.col): cell for cell in self.ordered}
        if len(self._names) != len(self.ordered):
            raise ValueError('同墙格号重复')
        if len(self._coordinates) != len(self.ordered):
            raise ValueError('同墙坐标重复')
        if not any(cell.drawable for cell in self.ordered):
            raise ValueError('墙至少有一格可绘')

    def require_drawable(self, name):
        if not isinstance(name, str) or name not in self._names or not self._names[name].drawable:
            raise CellNotFound('未知或不可绘墙格')
        return self._names[name]

    def at(self, row, col):
        return self._coordinates.get((row, col))
