import json

from tests.http_fixture import ORDER, WALL, WorkshopCase, checked, report


class HandoffTests(WorkshopCase):
    def test_complete_handoff(self):
        painted = self.workshop.paint()
        proof = checked(self.workshop.freeze(), 201).value
        originals = self.source.forms().edits
        self.workshop.start_handoff()
        a = self.workshop.material('A')
        partial = checked(self.workshop.deliver(a), 200).value
        self.assertEqual(partial['status'], 'pending')
        self.assertEqual(partial['missing'], ['B'])
        self.assertIsNone(partial['receipt'])
        self.assertEqual(set(self.target.forms().edits), set())
        self.assertEqual(self.source.edit('A', {'red': 1}, originals['A']).status, 409)
        draft = json.loads(self.workshop.material('B', 'preview'))
        self.assertEqual(draft['base']['origin'], painted['B']['origin'])
        same_color = checked(self.source.edit('B', {'blue': 1}, originals['B']), 201).value
        checked(self.source.edit('C', {'black': 1}, originals['C']), 201)
        self.assertEqual(draft['base']['rgb'], same_color['rgb'])
        self.assertNotEqual(draft['base']['origin'], same_color['origin'])
        b = self.workshop.material('B')
        self.assertEqual(json.loads(b)['base']['origin'], same_color['origin'])
        result = checked(self.workshop.deliver(b), 200).value
        self.assertEqual(result['status'], 'taken_over')
        self.assertEqual(result['receipt']['cells'], ['A', 'B'])
        handoff = checked(self.target.request(f'/handoffs/{ORDER}'), 200).value
        self.assertEqual(handoff['cells']['B']['head']['origin'], same_color['origin'])
        markup = checked(self.target.request(f'/handoffs/{ORDER}', html=True), 200).text
        self.assertIn(f'jia · mural/B · #{same_color["origin"]["edit"]}', markup)
        layout = self.target.forms(f'/handoffs/{ORDER}').edits
        self.assertEqual(set(layout), {'A', 'B'})
        accepted = checked(self.target.edit('B', {'red': 1}, layout['B']), 201).value
        self.assertEqual(accepted['parent'], same_color['origin'])
        replay = checked(self.workshop.deliver(b), 200).value
        self.assertEqual(replay['receipt'], result['receipt'])
        self.assertEqual(self.target.page()['cells']['B']['head']['origin'], accepted['origin'])
        self.assertEqual(self.source.edit('B', {'red': 1}, originals['B']).status, 409)
        self.assertEqual(checked(self.source.request(f'/proofs/{proof["number"]}'), 200).value, proof)
        report('s1.late_source_identity', {'preview': draft['base'], 'late_edit': same_color},
               same_color['origin'], handoff['cells']['B']['head']['origin'],
               same_color['origin'], accepted['parent'],
               ['handoff/cutoff.py', 'handoff/intake.py', 'desk/pages.py', 'desk/history.py'],
               '以实际停办前最后一次网页受理响应的编辑号核对接手和后继，两个蓝色相同。')

    def test_invalid_scope(self):
        paint = self.workshop.paint()
        self.assertEqual(self.workshop.declare(()).status, 422)
        self.assertEqual(self.workshop.declare(('A', 'D')).status, 404)
        self.assertEqual(self.workshop.declare(('A', 'A')).status, 422)
        bad = {'wall': 'missing', 'order': ORDER, 'target': 'yi', 'cells': ['A']}
        self.assertEqual(self.source.request('/handoffs', data=bad).status, 404)
        self.assertEqual(self.target.request('/handoffs', data={**bad, 'wall': WALL}).status, 422)
        self.assertEqual(set(self.source.forms().edits), {'A', 'B', 'C'})
        self.assertEqual(self.source.page()['cells']['A']['head']['origin'], paint['A']['origin'])
        registered = self.workshop.start_handoff()
        self.assertEqual(checked(self.workshop.declare(('B', 'A')), 200).value, registered)
        self.assertEqual(self.workshop.declare(('A',)).status, 409)
        self.assertEqual(self.workshop.declare(('B', 'C'), order='another').status, 409)
        self.assertEqual(checked(self.workshop.declare(('C',), order='other'), 200).value['cells'], ['C'])
        self.assertEqual(checked(self.workshop.declare(), 200).value, registered)

    def test_reject_preview(self):
        self.workshop.paint()
        self.workshop.start_handoff()
        checked(self.workshop.deliver(self.workshop.material('A')), 200)
        draft = self.workshop.material('B', 'preview')
        late = checked(self.source.edit('B', {'blue': 1}), 201).value
        self.assertEqual(json.loads(draft)['base']['rgb'], late['rgb'])
        self.assertNotEqual(json.loads(draft)['base']['origin'], late['origin'])
        self.assertEqual(self.workshop.deliver(draft).status, 422)
        progress = self.target.request(f'/handoffs/{ORDER}').value
        self.assertEqual(progress['missing'], ['B'])
        self.assertIsNone(progress['receipt'])
        self.assertEqual(self.target.forms().edits, {})
        complete = checked(self.workshop.deliver(self.workshop.material('B')), 200).value
        self.assertEqual(complete['receipt']['bases']['B']['origin'], late['origin'])

    def test_reverse_delivery(self):
        originals = self.workshop.paint()
        self.workshop.start_handoff()
        a, b = self.workshop.material('A'), self.workshop.material('B')
        self.assertEqual(self.workshop.material('A'), a)
        first = checked(self.workshop.deliver(b), 200).value
        self.assertEqual(first['missing'], ['A'])
        self.assertIsNone(first['receipt'])
        self.assertEqual(self.target.forms().edits, {})
        complete = checked(self.workshop.deliver(a), 200).value
        receipt = complete['receipt']
        self.assertEqual(receipt['cells'], ['A', 'B'])
        self.assertEqual({cell: base['origin'] for cell, base in receipt['bases'].items()},
                         {cell: originals[cell]['origin'] for cell in ('A', 'B')})
        self.assertEqual(set(self.target.forms().edits), {'A', 'B'})

    def test_empty_base(self):
        checked(self.source.edit('B', {'blue': 1}), 201)
        self.workshop.start_handoff()
        a = self.workshop.material('A')
        self.assertIsNone(json.loads(a)['base'])
        checked(self.workshop.deliver(a), 200)
        complete = checked(self.workshop.deliver(self.workshop.material('B')), 200).value
        self.assertIsNone(complete['receipt']['bases']['A'])
        self.assertEqual(self.target.page()['cells']['A'], {'head': None, 'editable': True, 'history': []})
        edit = checked(self.target.edit('A', {'black': 1}), 201).value
        self.assertIsNone(edit['parent'])
        self.assertEqual(edit['rgb'], [0, 0, 0])

    def test_partial_intake(self):
        self.workshop.paint()
        self.workshop.start_handoff()
        self.assertEqual(self.target.request(f'/handoffs/{ORDER}').status, 404)
        a = self.workshop.material('A')
        progress = checked(self.workshop.deliver(a), 200).value
        self.assertEqual(progress['received'], ['A'])
        self.assertEqual(progress['missing'], ['B'])
        self.assertIsNone(progress['receipt'])
        self.assertEqual(checked(self.workshop.deliver(a), 200).value, progress)
        response = checked(self.target.request(f'/handoffs/{ORDER}', html=True), 200)
        self.assertIn('待齐', response.text)
        self.assertNotIn('data-receipt', response.text)
        self.assertEqual(self.target.forms(f'/handoffs/{ORDER}').edits, {})
        self.assertEqual(self.target.forms().edits, {})
        for cell in ('A', 'B'):
            attempt = self.target.request('/edits', data={'wall': WALL, 'cell': cell, 'recipe': {'red': 1}})
            self.assertEqual(attempt.status, 409)
            self.assertEqual(self.target.page()['cells'][cell]['history'], [])

    def test_conflicting_piece_keeps_first(self):
        originals = self.workshop.paint()
        self.workshop.start_handoff()
        a = self.workshop.material('A')
        first = checked(self.workshop.deliver(a), 200).value
        other = json.loads(a)
        other['base']['origin']['edit'] += 10
        self.assertEqual(self.workshop.deliver(json.dumps(other).encode()).status, 409)
        wrong_scope = json.loads(a)
        wrong_scope['scope']['cells'] = ['A', 'C']
        self.assertEqual(self.workshop.deliver(json.dumps(wrong_scope).encode()).status, 409)
        self.assertEqual(checked(self.workshop.deliver(a), 200).value, first)
        final = checked(self.workshop.deliver(self.workshop.material('B')), 200).value
        self.assertEqual(final['receipt']['bases']['A']['origin'], originals['A']['origin'])

    def test_wrong_envelope(self):
        self.workshop.paint()
        self.workshop.start_handoff()
        a = self.workshop.material('A')
        self.assertEqual(self.source.request('/handoff-intake', raw=a).status, 422)
        self.assertEqual(self.target.request('/handoff-intake', form={'order': 'other', 'material': a}).status, 409)
        unknown = json.loads(a)
        unknown['scope']['wall'] = 'other-wall'
        unknown['base']['origin']['wall'] = 'other-wall'
        self.assertEqual(self.workshop.deliver(json.dumps(unknown).encode()).status, 404)
        outside = json.loads(a)
        outside['cell'] = 'C'
        self.assertEqual(self.workshop.deliver(json.dumps(outside).encode()).status, 422)
        self.assertEqual(self.target.request(f'/handoffs/{ORDER}').status, 404)
        self.assertEqual(checked(self.workshop.deliver(a), 200).value['received'], ['A'])

    def test_old_form_and_remaining_cell(self):
        self.workshop.paint()
        old = self.source.forms().edits
        self.workshop.start_handoff()
        self.assertEqual(set(self.source.forms().edits), {'A', 'B', 'C'})
        self.workshop.material('A')
        closed = self.source.page()['cells']['A']
        self.assertEqual(self.source.edit('A', {'red': 1}, old['A']).status, 409)
        self.assertEqual(self.source.page()['cells']['A'], closed)
        checked(self.source.edit('B', {'blue': 1}, old['B']), 201)
        saved = checked(self.source.edit('C', {'red': 1}, old['C']), 201).value
        self.assertEqual(saved['origin']['cell'], 'C')
        self.assertEqual(set(self.source.forms().edits), {'B', 'C'})

    def test_repeat_after_edit(self):
        self.workshop.paint()
        self.workshop.start_handoff()
        a, b = self.workshop.material('A'), self.workshop.material('B')
        checked(self.workshop.deliver(a), 200)
        original = checked(self.workshop.deliver(b), 200).value['receipt']
        changed = checked(self.target.edit('B', {'white': 1}), 201).value
        before = self.target.page()['cells']['B']
        self.assertEqual(before['head']['origin'], changed['origin'])
        for piece in (b, a, b):
            self.assertEqual(checked(self.workshop.deliver(piece), 200).value['receipt'], original)
        conflicting = json.loads(b)
        conflicting['base']['rgb'] = [1, 2, 3]
        self.assertEqual(self.workshop.deliver(json.dumps(conflicting).encode()).status, 409)
        self.assertEqual(self.target.page()['cells']['B'], before)
        self.assertEqual(checked(self.target.request(f'/handoffs/{ORDER}'), 200).value['receipt'], original)
