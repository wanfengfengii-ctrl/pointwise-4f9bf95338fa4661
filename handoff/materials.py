import json
from dataclasses import dataclass

from desk.history import EditHead, dump_json
from wall.cells import require_identifier


class HandoffConflict(ValueError):
    pass


class HandoffNotFound(LookupError):
    pass


@dataclass(frozen=True)
class HandoffScope:
    order: str
    wall: str
    source: str
    target: str
    cells: tuple[str, ...]

    def as_dict(self):
        return {
            'order': self.order, 'wall': self.wall,
            'source': self.source, 'target': self.target, 'cells': list(self.cells),
        }

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or set(value) != {'order', 'wall', 'source', 'target', 'cells'}:
            raise ValueError('材料缺少完整交班范围')
        order, wall, source, target = (require_identifier(value[key]) for key in ('order', 'wall', 'source', 'target'))
        if (source, target) != ('jia', 'yi'):
            raise ValueError('交班双方须为甲台至乙台')
        cells = value['cells']
        if not isinstance(cells, list) or not cells:
            raise ValueError('交班须至少选择一格')
        names = tuple(sorted(require_identifier(cell) for cell in cells))
        if len(set(names)) != len(names):
            raise ValueError('交班选格不能重复')
        return cls(order, wall, source, target, names)


@dataclass(frozen=True)
class HandoffPiece:
    scope: HandoffScope
    cell: str
    kind: str
    base: EditHead | None

    def as_dict(self):
        return {
            'version': 1, 'scope': self.scope.as_dict(), 'cell': self.cell, 'kind': self.kind,
            'base': None if self.base is None else self.base.as_dict(),
        }


def validate_piece(piece):
    if piece.kind not in ('preview', 'cutoff') or piece.cell not in piece.scope.cells:
        raise ValueError('材料类型无效或墙格超出选格范围')
    if piece.base is not None:
        origin = piece.base.origin
        if (origin.desk, origin.wall, origin.cell) != (piece.scope.source, piece.scope.wall, piece.cell):
            raise ValueError('材料底稿出处与原台墙格不符')
    return piece


def encode_piece(piece):
    return dump_json(validate_piece(piece).as_dict())


def decode_piece(value):
    if isinstance(value, (str, bytes)):
        value = json.loads(value)
    if not isinstance(value, dict) or set(value) != {'version', 'scope', 'cell', 'kind', 'base'}:
        raise ValueError('交班材料字段不全')
    if type(value['version']) is not int or value['version'] != 1:
        raise ValueError('交班材料版本不受支持')
    scope = HandoffScope.from_dict(value['scope'])
    base = None if value['base'] is None else EditHead.from_dict(value['base'])
    return validate_piece(HandoffPiece(scope, require_identifier(value['cell']), value['kind'], base))
