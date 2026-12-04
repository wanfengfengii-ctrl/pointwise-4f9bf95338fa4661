import json
import unittest
from contextlib import ExitStack
from dataclasses import dataclass
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from desk.http_app import DESKS, SAMPLE, build_handler, open_workspace


WALL = 'mural'
ORDER = 'morning'


class WallForms(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.edits = {}
        self.previews = {}
        self.current = None
        self.feed(markup)

    def handle_starttag(self, tag, attributes):
        fields = dict(attributes)
        if tag == 'form':
            self.current = None
            if 'data-edit-cell' in fields:
                self.current = self.edits.setdefault(fields['data-edit-cell'], {})
            if 'data-preview-cell' in fields:
                self.current = self.previews.setdefault(fields['data-preview-cell'], {})
        elif tag == 'input' and self.current is not None and 'name' in fields:
            self.current[fields['name']] = fields.get('value', '')

    def handle_endtag(self, tag):
        if tag == 'form':
            self.current = None


@dataclass(frozen=True)
class Reply:
    status: int
    raw: bytes

    @property
    def text(self):
        return self.raw.decode('utf-8')

    @property
    def value(self):
        return json.loads(self.raw)


def checked(reply, status):
    if reply.status != status:
        raise AssertionError(f'HTTP {reply.status}，预期 {status}：{reply.text}')
    return reply


class Client:
    def __init__(self, port):
        self.base = f'http://127.0.0.1:{port}'
        self.cookie = ''

    def request(self, path, *, data=None, form=None, raw=None, html=False):
        headers = {'Accept': 'text/html' if html else 'application/json', 'Cookie': self.cookie}
        if form is not None:
            body = urlencode(form).encode()
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        elif data is not None or raw is not None:
            body = raw if raw is not None else json.dumps(data).encode()
            headers['Content-Type'] = 'application/json'
        else:
            body = None
        request = Request(self.base + path, data=body, headers=headers)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            cookie = response.headers.get('Set-Cookie')
            if cookie:
                self.cookie = cookie.split(';', 1)[0]
            return Reply(response.status, response.read())

    def page(self):
        return checked(self.request(f'/walls/{WALL}'), 200).value

    def forms(self, path=f'/walls/{WALL}'):
        return WallForms(checked(self.request(path, html=True), 200).text)

    def edit(self, cell, recipe, fields=None, *, html=False):
        if fields is None:
            fields = self.forms().edits[cell]
        form = {key: value for key, value in fields.items() if not key.startswith('part.')}
        form.update({f'part.{name}': value for name, value in recipe.items()})
        return self.request('/edits', form=form, html=html)

    def preview(self, cell, recipe):
        fields = self.forms().previews[cell]
        form = {key: value for key, value in fields.items() if not key.startswith('part.')}
        form.update({f'part.{name}': value for name, value in recipe.items()})
        return self.request('/preview', form=form)


class Workshop:
    def __init__(self, root, sample=SAMPLE):
        self.root = Path(root)
        self.sample = sample
        self._stack = None
        self.clients = {}

    def __enter__(self):
        workspace = open_workspace(self.root, self.sample)
        stack = ExitStack()
        with stack:
            for desk in DESKS:
                server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), build_handler(workspace, desk)))
                thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
                thread.start()
                stack.callback(self._stop_server, server, thread)
                self.clients[desk] = Client(server.server_port)
            self._stack = stack.pop_all()
        return self

    @staticmethod
    def _stop_server(server, thread):
        server.shutdown()
        thread.join(timeout=5)
        if thread.is_alive():
            raise RuntimeError('本机工作台没有退出')

    def __exit__(self, *error):
        if self._stack is not None:
            self._stack.close()
            self._stack = None

    def restart(self):
        self.__exit__()
        self.__enter__()

    @property
    def source(self):
        return self.clients['jia']

    @property
    def target(self):
        return self.clients['yi']

    def declare(self, cells=('A', 'B'), order=ORDER):
        return self.source.request('/handoffs', data={'wall': WALL, 'order': order, 'target': 'yi',
                                                      'cells': list(cells)})

    def material(self, cell, action='stop', order=ORDER):
        return checked(self.source.request('/handoffs', data={'wall': WALL, 'order': order,
                                                              'cell': cell, 'action': action}), 200).raw

    def deliver(self, body):
        return self.target.request('/handoff-intake', raw=body)

    def start_handoff(self):
        return checked(self.declare(), 200).value

    def take_over(self):
        self.start_handoff()
        checked(self.deliver(self.material('A')), 200)
        return checked(self.deliver(self.material('B')), 200).value

    def paint(self):
        recipes = {'A': {'black': 1, 'micro': 1}, 'B': {'blue': 1}, 'C': {'black': 1}}
        return {cell: checked(self.source.edit(cell, recipe), 201).value for cell, recipe in recipes.items()}

    def freeze(self):
        return self.source.request('/proofs', data={'wall': WALL})


class WorkshopCase(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.workshop = self.enterContext(Workshop(self.directory))

    @property
    def source(self):
        return self.workshop.source

    @property
    def target(self):
        return self.workshop.target


def report(case_id, input_value, expected, actual, downstream_expected, downstream_actual, code_paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id, 'input': input_value, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': code_paths, 'oracle': oracle,
    }, ensure_ascii=False, sort_keys=True), flush=True)


def demo():
    with TemporaryDirectory() as directory, Workshop(directory) as wall:
        preview = checked(wall.source.preview('A', {'black': 1, 'micro': 1}), 200).value
        painted = wall.paint()
        wall.start_handoff()
        first = checked(wall.deliver(wall.material('A')), 200).value
        late = checked(wall.source.edit('B', {'blue': 1}), 201).value
        final = checked(wall.deliver(wall.material('B')), 200).value
        proof = checked(wall.freeze(), 201).value
        readback = checked(wall.target.request(f'/proofs/{proof["number"]}'), 200).value
        expected_edges = [{'cells': ['A', 'B'], 'difference': 174}, {'cells': ['B', 'C'], 'difference': 180}]
        if preview['rgb'] != [1, 2, 3] or painted['A']['rgb'] != preview['rgb']:
            raise AssertionError('试色与正式稿的整数混色不符')
        if first['status'] != 'pending' or first['receipt'] is not None or first['missing'] != ['B']:
            raise AssertionError('第一件到达时应待齐')
        if final['receipt']['bases']['B']['origin'] != late['origin']:
            raise AssertionError('接手底稿应来自 B 停办前末次编辑')
        if proof['edges'] != expected_edges or readback != proof:
            raise AssertionError('共享边结果或定稿读回不符')
        print(json.dumps({'preview': preview, 'first_delivery': first, 'takeover': final, 'proof': readback},
                         ensure_ascii=False, indent=2))
        report('f1.coverage_order', {'colors': [painted[cell]['rgb'] for cell in ('A', 'B', 'C')]},
               expected_edges, proof['edges'], expected_edges, readback['edges'],
               ['wall/neighbors.py', 'palette/contrast.py', 'proof/coverage.py', 'proof/store.py'],
               '只列共享边 A–B、B–C。三个通道和分别为 6、180、0。')


if __name__ == '__main__':
    demo()
