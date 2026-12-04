import json
from dataclasses import dataclass

from palette.swatches import rgb_channels
from wall.cells import require_identifier


def dump_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


@dataclass(frozen=True)
class EditOrigin:
    desk: str
    wall: str
    cell: str
    edit: int

    def as_dict(self):
        return {'desk': self.desk, 'wall': self.wall, 'cell': self.cell, 'edit': self.edit}

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or set(value) != {'desk', 'wall', 'cell', 'edit'}:
            raise ValueError('编辑出处字段不全')
        desk, wall, cell = (require_identifier(value[key]) for key in ('desk', 'wall', 'cell'))
        edit = value['edit']
        if type(edit) is not int or edit <= 0:
            raise ValueError('原编辑号须为正整数')
        return cls(desk, wall, cell, edit)


@dataclass(frozen=True)
class EditHead:
    rgb: tuple[int, int, int]
    origin: EditOrigin

    def as_dict(self):
        return {'rgb': list(self.rgb), 'origin': self.origin.as_dict()}

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict) or set(value) != {'rgb', 'origin'}:
            raise ValueError('底稿需要颜色及编辑出处')
        return cls(rgb_channels(value['rgb']), EditOrigin.from_dict(value['origin']))


@dataclass(frozen=True)
class EditRecord:
    head: EditHead
    recipe: dict[str, int]
    parent: EditOrigin | None

    def as_dict(self):
        return {
            **self.head.as_dict(),
            'recipe': self.recipe,
            'parent': self.parent.as_dict() if self.parent else None,
        }


def read_effective_head(db, wall, cell):
    row = db.execute('SELECT body FROM cell_heads WHERE wall = ? AND cell = ?', (wall, cell)).fetchone()
    if row is None or row['body'] is None:
        return None
    return EditHead.from_dict(json.loads(row['body']))


def _store_head(db, wall, cell, head):
    body = None if head is None else dump_json(head.as_dict())
    db.execute(
        'INSERT INTO cell_heads VALUES (?, ?, ?) '
        'ON CONFLICT (wall, cell) DO UPDATE SET body = excluded.body',
        (wall, cell, body),
    )


def store_inherited_base(db, wall, cell, head):
    _store_head(db, wall, cell, head)


def append_edit(db, desk, wall, cell, recipe, rgb):
    current = read_effective_head(db, wall, cell)
    parent = current.origin if current else None
    amounts = dict(recipe.parts)
    cursor = db.execute(
        'INSERT INTO edits (wall, cell, rgb, recipe, parent) VALUES (?, ?, ?, ?, ?)',
        (wall, cell, dump_json(rgb), dump_json(amounts), dump_json(parent.as_dict()) if parent else None),
    )
    head = EditHead(rgb, EditOrigin(desk, wall, cell, cursor.lastrowid))
    _store_head(db, wall, cell, head)
    return EditRecord(head, amounts, parent)


def list_edits(db, desk, wall, cell):
    rows = db.execute(
        'SELECT id, rgb, recipe, parent FROM edits WHERE wall = ? AND cell = ? ORDER BY id',
        (wall, cell),
    )
    for row in rows:
        origin = EditOrigin(desk, wall, cell, row['id'])
        parent = EditOrigin.from_dict(json.loads(row['parent'])) if row['parent'] is not None else None
        yield EditRecord(EditHead(tuple(json.loads(row['rgb'])), origin), json.loads(row['recipe']), parent)
