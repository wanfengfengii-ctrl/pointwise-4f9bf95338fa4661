import argparse
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_hex
from urllib.parse import parse_qs, quote, unquote, urlsplit

from desk.edits import EditUnavailable, submit_edit
from desk.forms import recipe_fields
from desk.history import dump_json, read_effective_head
from desk.local_store import (check_configuration, desk_transaction, initialize_desk,
                              open_desk_store, read_form_secret)
from desk.pages import (frame, read_page_cells, render_edit_result, render_handoff_page,
                        render_material, render_preview, render_proof, render_wall_page, text)
from handoff.intake import receive_piece
from handoff.issue import declare_handoff, issue_handoff
from handoff.materials import HandoffConflict, HandoffNotFound, decode_piece, encode_piece
from handoff.progress import read_handoff_progress
from palette.preview import preview_recipe
from palette.swatches import load_swatches
from proof.freeze import ProofIncomplete, freeze_wall
from proof.readback import ProofNotFound, read_proof
from proof.store import initialize_proof_store
from wall.cells import CellNotFound
from wall.layout import WallNotFound, load_canvases, require_canvas
from wall.outline import ordered_drawable_cells


SAMPLE = Path(__file__).resolve().parents[1] / 'sample.json'
DESKS = ('jia', 'yi')


@dataclass(frozen=True)
class Workspace:
    canvases: dict
    swatches: dict
    paths: dict
    proof_path: Path


def open_workspace(directory, sample=SAMPLE):
    directory = Path(directory)
    config = json.loads(Path(sample).read_text(encoding='utf-8'))
    canvases, swatches = load_canvases(config), load_swatches(config)
    normalized = {
        'walls': {name: [(cell.name, cell.row, cell.col, cell.drawable) for cell in canvas.cells.ordered]
                  for name, canvas in canvases.items()},
        'swatches': {name: swatch.rgb for name, swatch in swatches.items()},
    }
    fingerprint = hashlib.sha256(dump_json(normalized).encode()).hexdigest()
    paths = {desk: directory / f'{desk}.sqlite3' for desk in DESKS}
    proof_path = directory / 'proofs.sqlite3'
    for owner, path in {**paths, 'proof': proof_path}.items():
        check_configuration(path, owner, fingerprint)
    directory.mkdir(parents=True, exist_ok=True)
    for desk, path in paths.items():
        initialize_desk(path, desk, canvases, fingerprint)
    initialize_proof_store(proof_path, fingerprint)
    return Workspace(canvases, swatches, paths, proof_path)


def _client_session(header, cookie_name):
    cookies = SimpleCookie()
    try:
        cookies.load(header)
    except CookieError:
        cookies.clear()
    value = cookies[cookie_name].value if cookie_name in cookies else ''
    return value if re.fullmatch(r'[a-f0-9]{32}', value) else token_hex(16)


class RequestError(ValueError):
    pass


def build_handler(workspace, desk):
    if desk not in DESKS:
        raise ValueError('未知工作台')
    cookie_name = f'mural_{desk}'

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._serve(self._get)

        def do_POST(self):
            self._serve(self._post)

        def _serve(self, route):
            self.session = _client_session(self.headers.get('Cookie', ''), cookie_name)
            self.json_client = 'application/json' in self.headers.get('Accept', '')
            segments = urlsplit(self.path).path.removeprefix('/').split('/')
            path = tuple(unquote(segment) for segment in segments)
            try:
                route(path)
            except (WallNotFound, CellNotFound, HandoffNotFound, ProofNotFound) as error:
                self._error(404, str(error))
            except (EditUnavailable, HandoffConflict) as error:
                self._error(409, str(error))
            except ProofIncomplete as error:
                self._error(409, str(error), review=error.review.as_dict())
            except RequestError as error:
                self._error(400, str(error))
            except ValueError as error:
                self._error(422, str(error))
            except sqlite3.OperationalError as error:
                code = getattr(error, 'sqlite_errorcode', 0)
                if code & 255 not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                self._error(503, '存储暂忙，请重试本次操作')

        def _reply(self, status, value, render=None):
            if self.json_client or render is None:
                body = dump_json(value).encode()
                media_type = 'application/json'
            else:
                body = render().encode()
                media_type = 'text/html'
            self.send_response(status)
            self.send_header('Content-Type', f'{media_type}; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Set-Cookie', f'{cookie_name}={self.session}; Path=/; HttpOnly; SameSite=Lax')
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status, error, **details):
            def page():
                body = ''
                if 'review' in details:
                    review = details['review']
                    body = f'<p>缺格 {text("、".join(review["missing"]))}</p>'
                    body += f'<p>待齐交班 {text("、".join(review["pending"]))}</p>'
                return frame(error, body)
            self._reply(status, {'error': error, **details}, page)

        def _fields(self):
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 1_048_576:
                    raise ValueError('请求正文大小无效')
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError('请求正文未传完')
                media_type = self.headers.get_content_type()
                if media_type == 'application/json':
                    value = json.loads(raw.decode('utf-8'))
                    if not isinstance(value, dict):
                        raise ValueError('请求正文须为 JSON 对象')
                    return value
                if media_type == 'application/x-www-form-urlencoded':
                    values = parse_qs(raw.decode('utf-8'), keep_blank_values=True, errors='strict', max_num_fields=512)
                    if any(len(items) != 1 for items in values.values()):
                        raise ValueError('表单字段重复')
                    return {key: items[0] for key, items in values.items()}
                raise ValueError('请求须使用 JSON 或网页表单')
            except ValueError as error:
                raise RequestError(str(error)) from error

        def _canvas(self, name):
            return require_canvas(workspace.canvases, name)

        def _desk_db(self):
            return closing(open_desk_store(workspace.paths[desk]))

        def _get(self, path):
            if path == ('',):
                names = sorted(workspace.canvases)
                links = ''.join(f'<li><a href="/walls/{quote(name)}">{text(name)}</a></li>' for name in names)
                self._reply(200, {'desk': desk, 'walls': names}, lambda: frame('墙面', f'<ul>{links}</ul>'))
            elif len(path) == 2 and path[0] == 'walls':
                self._wall_page(self._canvas(path[1]))
            elif len(path) == 2 and path[0] == 'handoffs':
                self._handoff_page(path[1])
            elif len(path) == 2 and path[0] == 'proofs':
                proof = read_proof(workspace.proof_path, path[1])
                self._reply(200, proof.as_dict(), lambda: render_proof(proof))
            else:
                self._error(404, '未知页面')

        def _wall_page(self, canvas):
            with self._desk_db() as db, desk_transaction(db):
                names = [cell.name for cell in ordered_drawable_cells(canvas)]
                cells = read_page_cells(db, desk, canvas, names)
                secret = read_form_secret(db)
            self._reply(200, {'wall': canvas.name, 'desk': desk, 'order': names, 'cells': cells},
                        lambda: render_wall_page(desk, canvas, cells, workspace.swatches, self.session, secret))

        def _handoff_page(self, order):
            with self._desk_db() as db, desk_transaction(db):
                progress = read_handoff_progress(db, order)
                canvas = self._canvas(progress.scope.wall)
                cells = read_page_cells(db, desk, canvas, progress.scope.cells) if progress.receipt else {}
                secret = read_form_secret(db)
            self._reply(200, {**progress.as_dict(), 'cells': cells},
                        lambda: render_handoff_page(desk, canvas, progress, cells, workspace.swatches,
                                                    self.session, secret))

        def _post(self, path):
            if path == ('handoff-intake',):
                self._intake(self._fields())
                return
            if path not in (('preview',), ('edits',), ('handoffs',), ('proofs',)):
                self._error(404, '未知页面')
                return
            fields = self._fields()
            canvas = self._canvas(fields.get('wall'))
            if path == ('proofs',):
                proof = freeze_wall(canvas, workspace.paths, workspace.proof_path)
                self._reply(201, proof.as_dict(), lambda: render_proof(proof))
            elif path == ('preview',):
                self._preview(canvas, fields)
            elif path == ('edits',):
                with self._desk_db() as db:
                    edit = submit_edit(db, desk, canvas, workspace.swatches, self.session, fields)
                self._reply(201, edit.as_dict(), lambda: render_edit_result(edit))
            else:
                self._issue(canvas, fields)

        def _preview(self, canvas, fields):
            with self._desk_db() as db, desk_transaction(db):
                def color(cell):
                    head = read_effective_head(db, canvas.name, cell)
                    return head.rgb if head is not None else None
                result = preview_recipe(canvas, fields.get('cell'), recipe_fields(fields), workspace.swatches, color)
            self._reply(200, result.as_dict(), lambda: render_preview(result))

        def _issue(self, canvas, fields):
            action = fields.get('action', 'declare')
            order = fields.get('order')
            with self._desk_db() as db:
                if action == 'declare':
                    cells = fields.get('cells')
                    if isinstance(cells, str):
                        cells = [cell.strip() for cell in cells.split(',')] if cells.strip() else []
                    scope = declare_handoff(db, desk, canvas, order, fields.get('target'), cells)
                    wall_link = f'<p><a href="/walls/{quote(canvas.name)}">返回墙面办理停办</a></p>'
                    self._reply(200, scope.as_dict(), lambda: frame(f'交班 {scope.order} 已登记', wall_link))
                elif action in ('preview', 'stop'):
                    piece = issue_handoff(db, desk, canvas, order, fields.get('cell'), preview=action == 'preview')
                    self._reply(200, piece.as_dict(), lambda: render_material(piece, encode_piece(piece)))
                else:
                    raise ValueError('未知交班动作')

        def _intake(self, fields):
            raw = fields['material'] if 'material' in fields else fields
            piece = decode_piece(raw)
            with self._desk_db() as db:
                receive_piece(db, desk, workspace.canvases, piece.as_dict(), expected_order=fields.get('order'))
                with desk_transaction(db):
                    progress = read_handoff_progress(db, piece.scope.order)
            order = quote(piece.scope.order)
            title = '整单已接手' if progress.receipt else '来件已收，仍待齐'
            link = f'<p><a href="/handoffs/{order}">查看交班 {text(piece.scope.order)}</a></p>'
            self._reply(200, progress.as_dict(), lambda: frame(title, link))

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description='启动松柏共绘墙工作台')
    parser.add_argument('--desk', required=True, choices=DESKS)
    parser.add_argument('--data-dir', required=True, type=Path)
    parser.add_argument('--sample', type=Path, default=SAMPLE)
    parser.add_argument('--port', type=int)
    args = parser.parse_args(argv)
    try:
        workspace = open_workspace(args.data_dir, args.sample)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(2, f'初始化失败：{error}\n')
    port = args.port if args.port is not None else {'jia': 8761, 'yi': 8762}[args.desk]
    with ThreadingHTTPServer(('127.0.0.1', port), build_handler(workspace, args.desk)) as server:
        print(f'{args.desk} http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
