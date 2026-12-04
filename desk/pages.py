from html import escape
from urllib.parse import quote

from desk.edits import read_edit_access
from desk.forms import make_edit_form
from desk.history import list_edits, read_effective_head
from wall.outline import outline_rows


STYLE = '''
:root { color-scheme: light; font: 17px/1.5 system-ui, sans-serif; color: #202b25; background: #f7f4ec; }
body { max-width: 68rem; margin: auto; padding: 1.5rem; }
a { color: #125340; } h1, h2, h3 { line-height: 1.2; }
.grid { display: grid; gap: .85rem; margin: 1rem 0; grid-template-columns: repeat(var(--columns), minmax(0, 1fr)); }
.tile, .panel { background: #fffdf8; border: 1px solid #b5bcae; border-radius: .55rem; padding: 1rem; }
.hole { border: 1px dashed #a3a694; border-radius: .55rem; min-height: 4rem; }
.color { display: inline-block; width: 1.15rem; height: 1.15rem; vertical-align: -.18em; border: 1px solid #718074; border-radius: .2rem; }
form { margin-block: .6rem; } label { display: inline-block; margin: .3rem .5rem .3rem 0; }
input, textarea, button, select { font: inherit; } input[type=number] { width: 4rem; }
button { background: #1a614b; color: white; border: 0; border-radius: .3rem; padding: .35rem .65rem; cursor: pointer; }
textarea { display: block; box-sizing: border-box; width: 100%; min-height: 7rem; }
.panel { margin-block: 1rem; } table { border-collapse: collapse; } td, th { text-align: left; padding: .4rem .7rem; border-bottom: 1px solid #c6cabb; }
@media (max-width: 50rem) { .grid { grid-template-columns: repeat(var(--columns), minmax(12rem, 1fr)); overflow-x: auto; } }
'''


def text(value):
    return escape(str(value), quote=True)


def frame(title, body):
    return (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{text(title)} · 松柏共绘墙</title><style>{STYLE}</style></head>'
            f'<body><nav><a href="/">松柏共绘墙</a></nav><main><h1>{text(title)}</h1>{body}</main></body></html>')


def _wall_link(wall):
    return f'<a href="/walls/{quote(wall, safe="")}">返回墙面 {text(wall)}</a>'


def _origin(origin):
    if origin is None:
        return '无前序稿'
    return text(f"{origin['desk']} · {origin['wall']}/{origin['cell']} · #{origin['edit']}")


def _color(rgb):
    if rgb is None:
        return '未绘'
    color = ', '.join(str(channel) for channel in rgb)
    return f'<span class="color" aria-hidden="true" style="background:rgb({color})"></span> ({color})'


def _hidden(name, value):
    return f'<input type="hidden" name="{text(name)}" value="{text(value)}">'


def read_page_cells(db, desk, canvas, names):
    cells = {}
    for name in names:
        head = read_effective_head(db, canvas.name, name)
        cells[name] = {
            'head': head.as_dict() if head else None,
            'editable': read_edit_access(db, canvas.name, name),
            'history': [entry.as_dict() for entry in list_edits(db, desk, canvas.name, name)],
        }
    return cells


def _recipe_form(canvas, name, swatches, *, edit=None):
    targets = _hidden('wall', canvas.name) + _hidden('cell', name)
    kind = f'data-edit-cell="{text(name)}"' if edit else f'data-preview-cell="{text(name)}"'
    if edit:
        targets += _hidden('token', edit.token)
    inputs = ''.join(f'<label>{text(swatch)} <input type="number" min="0" step="1" '
                     f'name="part.{text(swatch)}" value="0"></label>' for swatch in swatches)
    endpoint, label = ('edits', '保存正式稿') if edit else ('preview', '试色')
    return f'<form method="post" action="/{endpoint}" {kind}>{targets}{inputs}<button>{label}</button></form>'


def _card(desk, canvas, name, entry, swatches, session, secret, *, show_preview):
    head = entry['head']
    detail = f'<p>{_color(head["rgb"] if head else None)}</p>'
    if head:
        detail += f'<p>出处 {_origin(head["origin"])}</p>'
    if entry['history']:
        history = ''.join(f'<li>{_origin(record["origin"])} {_color(record["rgb"])}，'
                          f'前序 {_origin(record["parent"])}</li>' for record in entry['history'])
        detail += f'<details><summary>本台编辑历史</summary><ol>{history}</ol></details>'
    if entry['editable']:
        form = make_edit_form(secret, desk, session, canvas.name, name)
        detail += _recipe_form(canvas, name, swatches, edit=form)
    else:
        detail += '<p>本台当前不可编辑</p>'
    if show_preview:
        detail += _recipe_form(canvas, name, swatches)
    return f'<article class="tile" data-cell="{text(name)}"><h3>墙格 {text(name)}</h3>{detail}</article>'


def _wall_actions(desk, canvas):
    wall = _hidden('wall', canvas.name)
    if desk == 'jia':
        handoff = ('<section class="panel"><h2>办理交班</h2><form method="post" action="/handoffs">'
                   f'{wall}{_hidden("target", "yi")}<label>交班号 <input name="order" required></label>'
                   '<label>选格 <input name="cells" placeholder="A,B"></label>'
                   '<label>本次办理格 <input name="cell"></label>'
                   '<button name="action" value="declare">登记整单</button> '
                   '<button name="action" value="preview">查看格稿</button> '
                   '<button name="action" value="stop">停办并领取原件</button></form></section>')
    else:
        handoff = ('<section class="panel"><h2>接收交班</h2><form method="post" action="/handoff-intake">'
                   '<label>办理交班号 <input name="order" required></label>'
                   '<label for="material">原台材料</label><textarea id="material" name="material" required></textarea>'
                   '<button>交件</button></form></section>')
    return handoff + (f'<section class="panel"><form method="post" action="/proofs">{wall}'
                      '<button>封存整墙定稿</button></form></section>')


def render_wall_page(desk, canvas, cells, swatches, session, secret):
    rows = outline_rows(canvas)
    blocks = []
    for row in rows:
        for cell in row:
            if cell is None:
                blocks.append('<div class="hole" aria-label="墙形空位"></div>')
            elif not cell.drawable:
                blocks.append(f'<div class="tile">{text(cell.name)} · 非绘制格</div>')
            else:
                blocks.append(_card(desk, canvas, cell.name, cells[cell.name], swatches, session, secret,
                                    show_preview=True))
    label = '甲台' if desk == 'jia' else '乙台'
    grid = f'<div class="grid" style="--columns:{len(rows[0])}">{"".join(blocks)}</div>'
    return frame(f'{label} · 墙面 {canvas.name}', grid + _wall_actions(desk, canvas))


def render_handoff_page(desk, canvas, progress, cells, swatches, session, secret):
    if progress.receipt:
        receipt = progress.receipt
        body = f'<p data-receipt="{text(receipt.number)}">已接手 · 回执 {text(receipt.number)}</p>'
        body += '<h2>交班底稿</h2><ul>'
        for name in progress.scope.cells:
            base = receipt.bases[name]
            detail = f'{_color(base["rgb"])}，{_origin(base["origin"])}' if base else '未绘'
            body += f'<li>{text(name)} · {detail}</li>'
        body += '</ul><h2>接班工作区</h2>'
        body += ''.join(_card(desk, canvas, name, cells[name], swatches, session, secret, show_preview=False)
                        for name in progress.scope.cells)
    else:
        received = '、'.join(progress.received)
        missing = '、'.join(progress.missing)
        body = f'<p data-status="pending">待齐 · 已收 {text(received)} · 缺格 {text(missing)}</p>'
    return frame(f'交班 {progress.scope.order}', body + _wall_link(canvas.name))


def render_edit_result(record):
    value = record.as_dict()
    origin = value['origin']
    body = f'<p>墙格 {text(origin["cell"])} 已受理 {_origin(origin)} · {_color(value["rgb"])}</p>'
    return frame('正式稿已保存', body + _wall_link(origin['wall']))


def render_preview(result):
    body = f'<p>{text(result.cell)} · {_color(result.rgb)}</p><ul>'
    for neighbor in result.neighbors:
        difference = '未绘' if neighbor.difference is None else f'通道和差 {neighbor.difference}'
        body += f'<li>{text(neighbor.cell)} · {text(difference)}</li>'
    return frame('候选试色', body + '</ul>' + _wall_link(result.wall))


def render_material(piece, raw):
    title = '正式停办材料' if piece.kind == 'cutoff' else '选格预览'
    body = f'<p>{text(piece.scope.order)} · 墙格 {text(piece.cell)}</p>'
    body += f'<label for="piece">材料原文</label><textarea id="piece" readonly>{text(raw)}</textarea>'
    return frame(title, body + _wall_link(piece.scope.wall))


def _amount_recipe(parts):
    return '、'.join(f'{text(name)}×{amount}' for name, amount in sorted(parts.items())) or '零'


def _recipe_amount_fields(parts, swatches, prefix):
    return ''.join(f'<label>{text(swatch)} <input type="number" min="0" step="1" '
                   f'name="{text(prefix)}.{text(swatch)}" value="{parts.get(swatch, 0)}"></label>'
                   for swatch in swatches)


def _round_cup_panel(number, cup_desk, viewer, cup_status, swatches):
    desk_label = '甲' if cup_desk == 'jia' else '乙'
    body = (f'<h3>{desk_label}杯 · 墙格 {text(cup_status["cell"])}</h3>'
            f'<p>出处 {_origin(cup_status["origin"])} · 目标 {_color(cup_status["target_rgb"])}</p>'
            f'<p>杯底 {text(_amount_recipe(cup_status["base"]))}</p>')
    actual = cup_status['actual']
    if actual is not None:
        body += (f'<p data-actual="{text(actual["operation"])}">已实投 {text(actual["operation"])}，'
                 f'追加 {text(_amount_recipe(actual["add"]))} · {_color(actual["rgb"])}</p>')
        return f'<section class="panel" data-cup="{text(cup_desk)}">{body}</section>'
    allowed = cup_status['allowed']
    listing = '、'.join('空追加' if not add else _amount_recipe(add) for add in allowed)
    body += f'<p data-allowed="{len(allowed)}">本杯可办追加：{text(listing) or "无"}</p>'
    if cup_desk == viewer and allowed:
        body += ''.join(_mix_form(number, cup_desk, add, swatches, '空追加' if not add
                                  else _amount_recipe(add)) for add in allowed)
    return f'<section class="panel" data-cup="{text(cup_desk)}">{body}</section>'


def _mix_form(number, cup_desk, add, swatches, label):
    fields = ''.join(f'<input type="hidden" name="add.{text(swatch)}" value="{add.get(swatch, 0)}">'
                     for swatch in swatches)
    return (f'<form method="post" action="/resample-rounds/{text(number)}/mixes">'
            f'<input type="hidden" name="desk" value="{text(cup_desk)}">'
            f'<label>办理号 <input name="operation" required></label>{fields}'
            f'<button>实投 {text(label)}</button></form>')


def _compact(add):
    return '、'.join(f'{name}×{amount}' for name, amount in sorted(add.items())) or '空'


def render_round(number, status, desk, session, secret, swatches):
    policy = '固定发定' if status['policy'] == 'fixed' else '首杯选配'
    cup_status = status['cups'][desk]
    remaining = '、'.join(f'{text(name)}×{amount}' for name, amount in sorted(status['remaining'].items())) or '无'
    head = (f'<p data-round="{text(number)}">复样轮 {text(number)} · 定稿 {text(status["proof"])}</p>'
            f'<p data-policy="{text(status["policy"])}">口径：{text(policy)}</p>'
            f'<p data-remaining="{text(_compact(status["remaining"]))}">当前共料 {text(remaining)}</p>')
    if status['policy'] == 'fixed' and status['issued']:
        issued = '；'.join(f'{text(desk)} 杯 {text(_amount_recipe(add))}'
                           for desk, add in status['issued'].items())
        head += f'<p data-issued="1">已发定补料：{issued}</p>'
    cups = ''.join(_round_cup_panel(number, other, desk, status['cups'][other], swatches)
                   for other in ('jia', 'yi'))
    if status['resample']:
        signed = status['resample']
        sign_block = f'<p data-signed="{text(signed)}">复样已签出 S{text(signed.removeprefix("S"))} · <a href="/resamples/{text(signed)}">原号领取</a></p>'
    elif status['cups']['jia']['actual'] and status['cups']['yi']['actual']:
        sign_block = (f'<form method="post" action="/resamples"><input type="hidden" name="round" '
                      f'value="{text(number)}"><button>签出复样</button></form>')
    else:
        sign_block = '<p>两杯均实投后方可签出复样</p>'
    return frame(f'复样轮 {number}', head + cups + f'<section class="panel"><h2>签出</h2>{sign_block}</section>')


def render_resample(signed):
    rows = ''.join(
        f'<tr><th scope="row">{text(desk)}</th><td>{text(cup["cell"])}</td>'
        f'<td>{_origin(cup["origin"])}</td>'
        f'<td>{text(cup["actual"]["operation"])} · {text(_compact_plain(cup["actual"]["add"]))}</td>'
        f'<td>{_color(cup["actual"]["rgb"])}</td>'
        f'<td>{text(_compact_plain(cup["base"]))}</td></tr>'
        for desk, cup in signed['cups'].items())
    remaining = _compact_plain(signed['remaining'])
    body = ('<table><thead><tr><th>桌</th><th>格</th><th>原定稿出处</th><th>实调</th><th>成色</th>'
            '<th>杯底</th></tr></thead>'
            f'<tbody>{rows}</tbody></table>'
            f'<p data-resample="{text(signed["number"])}">复样 {text(signed["number"])} · '
            f'定稿 {text(signed["proof"])} · 轮 {text(signed["round"])}</p>'
            f'<p>余料 {text(remaining)}</p>')
    return frame(f'复样 {signed["number"]}', body)


def _compact_plain(add):
    return '、'.join(f'{name}×{amount}' for name, amount in sorted(add.items())) or '零追加'


def render_proof(proof, records=(), swatches=()):
    cells = ''.join(f'<tr><th scope="row">{text(row["cell"])}</th><td>{_color(row["rgb"])}</td>'
                    f'<td>{_origin(row["origin"])}</td></tr>' for row in proof.cells)
    edges = ''.join(f'<li>{text("–".join(edge["cells"]))} · {edge["difference"]}</li>' for edge in proof.edges)
    body = ('<table><thead><tr><th>墙格</th><th>校样</th><th>出处</th></tr></thead>'
            f'<tbody>{cells}</tbody></table><h2>共享边通道和差</h2><ul>{edges}</ul>')
    body += f'<p><a href="/proofs/{text(proof.number)}">原号领取</a> · {_wall_link(proof.wall)}</p>'
    if records:
        links = ''.join(f'<li><a href="/resample-rounds/{text(number)}">{text(number)}</a> · '
                        f'{text("固定发定" if body["policy"] == "fixed" else "首杯选配")}</li>'
                        for number, body in records)
        body += f'<h2>复样轮</h2><ul>{links}</ul>'
    if swatches:
        fields_for = ''.join(f'<option value="{text(row["cell"])}">{text(row["cell"])}</option>'
                             for row in proof.cells)
        base_inputs = ''.join(f'<input name="jia.base.{text(swatch)}" type="number" min="0" '
                              f'value="0" aria-label="甲杯底{text(swatch)}">'
                              for swatch in swatches)
        yi_inputs = ''.join(f'<input name="yi.base.{text(swatch)}" type="number" min="0" '
                            f'value="0" aria-label="乙杯底{text(swatch)}">'
                            for swatch in swatches)
        stock_inputs = ''.join(f'<input name="stock.{text(swatch)}" type="number" min="0" '
                               f'value="0" aria-label="共料{text(swatch)}">'
                               for swatch in swatches)
        body += ('<h2>开复样轮</h2><form method="post" action="/resample-rounds">'
                 f'<input type="hidden" name="proof" value="{text(proof.number)}">'
                 f'<label>甲杯格 <select name="jia.cell">{fields_for}</select></label>'
                 f'{base_inputs}'
                 f'<label>乙杯格 <select name="yi.cell">{fields_for}</select></label>'
                 f'{yi_inputs}{stock_inputs}<button>开轮</button></form>')
    return frame(f'整墙定稿 {proof.number}', body)
