import json

from desk.http_app import SAMPLE, open_workspace
from desk.local_store import ConfigurationConflict
from tests.http_fixture import ORDER, WALL, WorkshopCase, checked, report


class ProofDeskTests(WorkshopCase):
    def test_preview_and_edit(self):
        before = self.source.page()
        self.assertEqual(before['order'], ['A', 'B', 'C'])
        self.assertEqual(self.source.request('/walls/unknown').status, 404)
        self.assertIn('墙形空位', self.source.request('/walls/mural', html=True).text)
        origin_form = self.source.forms().edits['A']
        parts = {'black': 1, 'micro': 1}
        preview = checked(self.source.preview('A', parts), 200).value
        self.assertEqual(preview['rgb'], [1, 2, 3])
        self.assertEqual(preview['neighbors'], [{'cell': 'B', 'difference': None}])
        self.assertEqual(self.source.page(), before)
        response = checked(self.source.edit('A', parts, origin_form, html=True), 201)
        self.assertIn('正式稿已保存', response.text)
        self.assertIn('(1, 2, 3)', response.text)
        cell = self.source.page()['cells']['A']
        self.assertEqual(cell['head']['rgb'], [1, 2, 3])
        self.assertEqual(len(cell['history']), 1)
        self.assertGreater(cell['head']['origin']['edit'], 0)
        self.assertEqual(cell['history'][0]['origin'], cell['head']['origin'])
        self.assertEqual(cell['history'][0]['recipe'], parts)
        report('p1', {'swatches': [[0, 0, 0], [1, 3, 5]], 'parts': parts}, [1, 2, 3], preview['rgb'],
               {'rgb': [1, 2, 3], 'edits': 1}, {'rgb': cell['head']['rgb'], 'edits': len(cell['history'])},
               ['palette/mix.py', 'palette/preview.py', 'desk/edits.py', 'desk/history.py'],
               '三个整数通道的均值分别为 0.5、1.5、2.5，半数进一。')

    def test_neighbor_geometry(self):
        checked(self.source.edit('C', {'black': 1}), 201)
        before = self.source.page()
        a = checked(self.source.preview('A', {'blue': 1}), 200).value
        b = checked(self.source.preview('B', {'blue': 1}), 200).value
        self.assertEqual(a['neighbors'], [{'cell': 'B', 'difference': None}])
        self.assertEqual(b['neighbors'], [{'cell': 'A', 'difference': None}, {'cell': 'C', 'difference': 180}])
        self.assertEqual(self.source.page(), before)

    def test_same_color_history_and_form_binding(self):
        form = self.source.forms().edits['B']
        self.assertEqual(self.source.edit('C', {'blue': 1}, {**form, 'cell': 'C'}).status, 422)
        first = checked(self.source.edit('B', {'blue': 1}, form), 201).value
        second = checked(self.source.edit('B', {'blue': 1}, form), 201).value
        self.assertEqual(first['rgb'], second['rgb'])
        self.assertNotEqual(first['origin'], second['origin'])
        self.assertEqual(second['parent'], first['origin'])
        cells = self.source.page()['cells']
        self.assertEqual(cells['B']['history'], [first, second])
        self.assertEqual(cells['C']['history'], [])

    def test_zero_recipe(self):
        self.assertEqual(self.source.preview('A', {'black': 0, 'micro': 0}).status, 422)
        self.assertEqual(self.source.edit('A', {'black': 0, 'micro': 0}).status, 422)
        cell = self.source.page()['cells']['A']
        self.assertIsNone(cell['head'])
        self.assertEqual(cell['history'], [])

    def test_invalid_recipe_preserves_existing_edit(self):
        checked(self.source.edit('A', {'micro': 1}), 201)
        before = self.source.page()
        for parts in ({'micro': 0}, {'wrong-swatch': 1}, {'black': -1}, {'micro': '1.25'}):
            with self.subTest(parts=parts):
                self.assertEqual(self.source.preview('A', parts).status, 422)
                self.assertEqual(self.source.edit('A', parts).status, 422)
        form = self.source.forms().edits['A']
        self.assertEqual(self.source.request('/edits', data={**form, 'recipe': {'blue': True}}).status, 422)
        self.assertEqual(self.source.page(), before)

    def test_init_reopen(self):
        self.workshop.paint()
        receipt = self.workshop.take_over()['receipt']
        checked(self.target.edit('B', {'red': 1}), 201)
        source_page, target_page = self.source.page(), self.target.page()
        proof = checked(self.workshop.freeze(), 201).value
        material = self.workshop.material('B')
        self.workshop.restart()
        self.assertEqual(self.source.page(), source_page)
        self.assertEqual(self.target.page(), target_page)
        self.assertEqual(self.workshop.material('B'), material)
        self.assertEqual(checked(self.workshop.deliver(material), 200).value['receipt'], receipt)
        self.assertEqual(checked(self.target.request(f'/proofs/{proof["number"]}'), 200).value, proof)
        self.assertEqual(checked(self.target.request(f'/handoffs/{ORDER}'), 200).value['receipt'], receipt)
        config = json.loads(SAMPLE.read_text(encoding='utf-8'))
        config['swatches']['blue'] = [0, 0, 181]
        alternate = self.directory / 'alternate.json'
        alternate.write_text(json.dumps(config), encoding='utf-8')
        with self.assertRaises(ConfigurationConflict):
            open_workspace(self.directory, alternate)
        self.assertEqual(self.source.page(), source_page)
        self.assertEqual(self.target.page(), target_page)
        self.assertEqual(checked(self.source.request(f'/proofs/{proof["number"]}'), 200).value, proof)

    def test_invalid_wall_roster(self):
        base = json.loads(SAMPLE.read_text(encoding='utf-8'))
        path = self.directory / 'invalid.json'
        for new_cell in ({'id': 'A', 'row': 1, 'col': 0}, {'id': 'D', 'row': 0, 'col': 0}):
            with self.subTest(new_cell=new_cell):
                config = {'walls': [{'id': WALL, 'cells': [*base['walls'][0]['cells'], new_cell]}],
                          'swatches': base['swatches']}
                path.write_text(json.dumps(config), encoding='utf-8')
                with self.assertRaises(ValueError):
                    open_workspace(self.directory / 'invalid-workspace', path)
