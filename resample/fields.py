def _nested(fields, prefix):
    found = {}
    for key, value in fields.items():
        if key.startswith(prefix + '.'):
            found[key[len(prefix) + 1:]] = value
    return found


def round_input(fields):
    """把网页表单的 part/cup 点号字段整理成开轮所需的嵌套结构。

    JSON 调用已带 cups/stock 时原样返回；网页表单用
    proof、jia.cell、jia.base.色名、yi.cell、yi.base.色名、stock.色名。
    """
    if isinstance(fields.get('cups'), dict) or isinstance(fields.get('stock'), dict):
        return fields
    normalized = dict(fields)
    cups = {}
    for desk in ('jia', 'yi'):
        cell = fields.get(f'{desk}.cell', fields.get(f'{desk}_cell'))
        cups[desk] = {'cell': cell, 'base': _nested(fields, f'{desk}.base')}
    normalized['cups'] = cups
    normalized['stock'] = _nested(fields, 'stock')
    return normalized


def mix_input(fields):
    if isinstance(fields.get('add'), dict):
        return fields
    normalized = dict(fields)
    normalized['add'] = _nested(fields, 'add')
    return normalized
