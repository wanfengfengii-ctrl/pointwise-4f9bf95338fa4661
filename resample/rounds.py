from palette.resample import (allowed_adds, cup_color, matching_adds,
                              parse_amounts, plan_round)
from proof.readback import read_proof
from proof.round_store import (find_resample, find_resample_for_round,
                               insert_resample, insert_round, read_round,
                               store_round)
from wall.cells import CellNotFound, require_identifier
from wall.layout import require_canvas
from wall.neighbors import edge_neighbors


class RoundNotFound(LookupError):
    pass


class ResampleNotFound(LookupError):
    pass


class ResampleConflict(ValueError):
    pass


def _proof_view(proof_path, number):
    snapshot = read_proof(proof_path, number)
    return snapshot.wall, {row['cell']: row for row in snapshot.cells}, snapshot.number


def _parse_cups(fields):
    value = fields.get('cups')
    if not isinstance(value, dict) or set(value) != {'jia', 'yi'}:
        raise ValueError('两杯须分别给出甲、乙配方')
    cups = {}
    for desk in ('jia', 'yi'):
        cup = value[desk]
        if not isinstance(cup, dict) or set(cup) != {'cell', 'base'}:
            raise ValueError(f'{desk} 杯须含格号与杯底')
        cups[desk] = cup
    return cups


def _shares_edge(canvas, first, second):
    left = canvas.cells.require_drawable(first)
    return any(neighbor.name == second for neighbor in edge_neighbors(canvas, left))


def open_round(db, canvases, swatches, proof_path, fields, *, accepting_desk=None):
    if fields.get('proof') is None:
        raise ValueError('缺少定稿号')
    cups = _parse_cups(fields)
    stock = parse_amounts(fields.get('stock'), swatches, label='共料')
    wall, rows, proof_number = _proof_view(proof_path, fields.get('proof'))
    canvas = require_canvas(canvases, wall)
    prepared = {}
    for desk in ('jia', 'yi'):
        cup = cups[desk]
        try:
            cell = canvas.cells.require_drawable(cup['cell']).name
        except CellNotFound as error:
            raise RoundNotFound(str(error)) from error
        row = rows.get(cell)
        if row is None:
            raise RoundNotFound('定稿中无此格')
        if row['desk'] != desk:
            raise ResampleConflict(f'墙格 {cell} 不属于{desk}台的责任范围')
        if row['rgb'] is None:
            raise ResampleConflict('定稿未完成该格')
        base = parse_amounts(cup['base'], swatches, label=f'{desk} 杯底', minimum_total=1)
        prepared[desk] = {'cell': cell, 'row': row, 'base': base}
    if prepared['jia']['cell'] == prepared['yi']['cell']:
        raise ResampleConflict('两杯须为共享边的两个不同格')
    if not _shares_edge(canvas, prepared['jia']['cell'], prepared['yi']['cell']):
        raise ResampleConflict('两格未共享边')
    targets = {desk: tuple(prepared[desk]['row']['rgb']) for desk in ('jia', 'yi')}
    plan = plan_round((prepared['jia']['base'], targets['jia']),
                      (prepared['yi']['base'], targets['yi']), stock, swatches)
    if plan is None:
        raise ResampleConflict('两杯没有共同补法')
    body = {
        'proof': proof_number,
        'wall': wall,
        'stock': stock,
        'remaining': dict(stock),
        'policy': plan.policy,
        'issued': plan.issued,
        'resample': None,
        'cups': {
            desk: {
                'cell': prepared[desk]['cell'],
                'origin': prepared[desk]['row']['origin'],
                'target_rgb': list(targets[desk]),
                'base': prepared[desk]['base'],
                'actual': None,
            }
            for desk in ('jia', 'yi')
        },
    }
    number = insert_round(db, body)
    return number, body


def _receipt(number, proof, desk, cell, actual):
    return {
        'round': number, 'proof': proof, 'desk': desk, 'cell': cell,
        'operation': actual['operation'], 'add': actual['add'], 'rgb': actual['rgb'],
    }


def allowed_for_round(body, desk, swatches):
    cup = body['cups'][desk]
    other = body['cups']['yi' if desk == 'jia' else 'jia']
    if cup['actual'] is not None:
        return []
    remaining = body['remaining']
    if body['policy'] == 'fixed':
        return [dict(body['issued'][desk])]
    adds = matching_adds(cup['base'], cup['target_rgb'], remaining, swatches)
    if other['actual'] is not None:
        return [dict(add) for add in adds]
    kept = []
    for add in adds:
        limit = {name: remaining.get(name, 0) - add.get(name, 0) for name in remaining}
        if matching_adds(other['base'], other['target_rgb'], limit, swatches):
            kept.append(dict(add))
    return kept


def round_status(body, number, swatches):
    cups = {}
    for desk in ('jia', 'yi'):
        cup = body['cups'][desk]
        cups[desk] = {
            'cell': cup['cell'],
            'origin': cup['origin'],
            'target_rgb': cup['target_rgb'],
            'base': cup['base'],
            'allowed': allowed_for_round(body, desk, swatches),
            'actual': None if cup['actual'] is None else _receipt(number, body['proof'], desk,
                                                                 cup['cell'], cup['actual']),
        }
    return {
        'round': number, 'proof': body['proof'], 'policy': body['policy'],
        'issued': body['issued'] if body['policy'] == 'fixed' else None,
        'remaining': body['remaining'], 'resample': body['resample'], 'cups': cups,
    }


def _loaded(db, number):
    located = read_round(db, number)
    if located is None:
        raise RoundNotFound('未知复样轮号')
    return located


def _describe(field):
    return '、'.join(f'{name}×{amount}' for name, amount in sorted(field.items())) or '零追加'


def submit_mix(db, desk, number, swatches, fields):
    if desk not in ('jia', 'yi'):
        raise ValueError('所办桌无效')
    operation = require_identifier(fields.get('operation'))
    add = parse_amounts(fields.get('add'), swatches, label='实际追加')
    if fields.get('desk') != desk:
        raise ResampleConflict('所报桌号与受理工作台不符')
    row_id, body = _loaded(db, number)
    cup = body['cups'][desk]
    other = body['cups']['yi' if desk == 'jia' else 'jia']
    if cup['actual'] is not None:
        prior = cup['actual']
        if prior['operation'] == operation and prior['add'] == add:
            return _receipt(f'R{row_id}', body['proof'], desk, cup['cell'], prior), False
        raise ResampleConflict('本杯已实投，不得另报一笔或改参')
    if other['actual'] is not None and other['actual']['operation'] == operation:
        raise ResampleConflict('本轮该办理号已被另一杯使用')
    allowed = allowed_for_round(body, desk, swatches)
    if add not in allowed:
        if body['policy'] == 'fixed':
            raise ResampleConflict(f'须按已发定补料 {_describe(body["issued"][desk])} 办理')
        raise ResampleConflict('此追加不合当前许可，须给另一杯留出补法')
    target = tuple(cup['target_rgb'])
    rgb = cup_color(cup['base'], add, swatches)
    if rgb != target:
        raise ResampleConflict('追加后成色未达该格原目标')
    new_remaining = dict(body['remaining'])
    for name, amount in add.items():
        new_remaining[name] = new_remaining.get(name, 0) - amount
        if new_remaining[name] < 0:
            raise ResampleConflict('共料不足')
    cup['actual'] = {'operation': operation, 'add': add, 'rgb': list(rgb)}
    body['remaining'] = new_remaining
    store_round(db, row_id, body)
    return _receipt(f'R{row_id}', body['proof'], desk, cup['cell'], cup['actual']), True


def sign_resample(db, number):
    row_id, body = _loaded(db, number)
    number_label = f'R{row_id}'
    existing = find_resample_for_round(db, row_id)
    if existing is not None:
        return existing, False
    missing = [desk for desk in ('jia', 'yi') if body['cups'][desk]['actual'] is None]
    if missing:
        raise ResampleConflict('尚有杯未实投：' + '、'.join(missing))
    cups = {
        desk: {
            'cell': body['cups'][desk]['cell'],
            'origin': body['cups'][desk]['origin'],
            'base': body['cups'][desk]['base'],
            'actual': _receipt(number_label, body['proof'], desk, body['cups'][desk]['cell'],
                               body['cups'][desk]['actual']),
        }
        for desk in ('jia', 'yi')
    }
    payload = {'round': number_label, 'proof': body['proof'], 'remaining': body['remaining'], 'cups': cups}
    signed = insert_resample(db, row_id, payload)
    body['resample'] = signed['number']
    store_round(db, row_id, body)
    return signed, True


def read_resample(db, number):
    found = find_resample(db, number)
    if found is None:
        raise ResampleNotFound('未知复样号')
    return found
