from desk.forms import recipe_fields, require_form_target
from desk.history import append_edit, store_inherited_base
from desk.local_store import desk_transaction, read_form_secret
from palette.mix import mix_recipe
from palette.recipes import parse_recipe


class EditUnavailable(ValueError):
    pass


def read_edit_access(db, wall, cell):
    row = db.execute('SELECT writable FROM cell_access WHERE wall = ? AND cell = ?', (wall, cell)).fetchone()
    return row is not None and bool(row['writable'])


def close_cell_for_handoff(db, wall, cell):
    updated = db.execute(
        'UPDATE cell_access SET writable = 0 WHERE wall = ? AND cell = ? AND writable = 1',
        (wall, cell),
    )
    if updated.rowcount != 1:
        raise EditUnavailable('原台已无该格办理资格')


def install_handoff_base(db, wall, cell, head):
    updated = db.execute(
        'UPDATE cell_access SET writable = 1 WHERE wall = ? AND cell = ? AND writable = 0',
        (wall, cell),
    )
    if updated.rowcount != 1:
        raise EditUnavailable('接收台无法安装该格底稿')
    store_inherited_base(db, wall, cell, head)


def submit_edit(db, desk, canvas, swatches, session, fields):
    name = canvas.cells.require_drawable(fields.get('cell')).name
    with desk_transaction(db, write=True):
        if not read_edit_access(db, canvas.name, name):
            raise EditUnavailable('本台当前不可编辑该格')
        require_form_target(read_form_secret(db), desk, session, canvas.name, name, fields.get('token'))
        recipe = parse_recipe(recipe_fields(fields), swatches)
        return append_edit(db, desk, canvas.name, name, recipe, mix_recipe(recipe, swatches))
