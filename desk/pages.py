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


def render_proof(proof):
    cells = ''.join(f'<tr><th scope="row">{text(row["cell"])}</th><td>{_color(row["rgb"])}</td>'
                    f'<td>{_origin(row["origin"])}</td></tr>' for row in proof.cells)
    edges = ''.join(f'<li>{text("–".join(edge["cells"]))} · {edge["difference"]}</li>' for edge in proof.edges)
    body = ('<table><thead><tr><th>墙格</th><th>校样</th><th>出处</th></tr></thead>'
            f'<tbody>{cells}</tbody></table><h2>共享边通道和差</h2><ul>{edges}</ul>')
    body += f'<p><a href="/proofs/{text(proof.number)}">原号领取</a> · {_wall_link(proof.wall)}</p>'
    return frame(f'整墙定稿 {proof.number}', body)
