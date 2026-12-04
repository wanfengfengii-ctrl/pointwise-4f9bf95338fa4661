from tests.http_fixture import ORDER, WorkshopCase, checked, report


class WallProofTests(WorkshopCase):
    def test_frozen_readback(self):
        original = self.workshop.paint()
        takeover = self.workshop.take_over()
        first = checked(self.workshop.freeze(), 201).value
        cells = first['cells']
        self.assertEqual([(row['cell'], row['row'], row['col']) for row in cells],
                         [('A', 0, 0), ('B', 0, 1), ('C', 1, 1)])
        self.assertEqual([row['desk'] for row in cells], ['yi', 'yi', 'jia'])
        self.assertEqual([row['rgb'] for row in cells], [[1, 2, 3], [0, 0, 180], [0, 0, 0]])
        self.assertEqual(cells[1]['origin'], takeover['receipt']['bases']['B']['origin'])
        self.assertEqual(cells[1]['origin'], original['B']['origin'])
        expected_edges = [{'cells': ['A', 'B'], 'difference': 174}, {'cells': ['B', 'C'], 'difference': 180}]
        self.assertEqual(first['edges'], expected_edges)
        later = checked(self.target.edit('B', {'white': 1}), 201).value
        self.assertLess(later['origin']['edit'], original['B']['origin']['edit'])
        path = f'/proofs/{first["number"]}'
        readback = checked(self.source.request(path), 200).value
        self.assertEqual(readback, first)
        self.assertIn('174', checked(self.target.request(path, html=True), 200).text)
        new = checked(self.workshop.freeze(), 201).value
        self.assertNotEqual(new['number'], first['number'])
        self.assertEqual(new['cells'][1]['origin'], later['origin'])
        self.assertEqual(new['cells'][1]['rgb'], [255, 255, 255])
        self.assertEqual([row['difference'] for row in new['edges']], [759, 765])
        self.assertEqual(self.source.request('/proofs/P999').status, 404)
        report('f1.coverage_order', {'colors': [[1, 2, 3], [0, 0, 180], [0, 0, 0]]},
               expected_edges, first['edges'], expected_edges, readback['edges'],
               ['wall/neighbors.py', 'proof/coverage.py', 'proof/freeze.py', 'proof/readback.py'],
               '行列序 A、B、C。逐格 RGB 和为 6、180、0，按共享边取绝对差。')

    def test_proof_during_handoff(self):
        self.workshop.paint()
        old = checked(self.workshop.freeze(), 201).value
        self.workshop.start_handoff()
        declared = checked(self.workshop.freeze(), 409).value
        self.assertEqual(declared['review']['pending'], [ORDER])
        checked(self.workshop.deliver(self.workshop.material('A')), 200)
        pending = checked(self.workshop.freeze(), 409).value
        self.assertEqual(pending['review']['missing'], [])
        self.assertEqual(pending['review']['pending'], [ORDER])
        self.assertNotIn('number', pending)
        self.assertEqual(self.target.request('/proofs/P2').status, 404)
        self.assertEqual(checked(self.target.request(f'/proofs/{old["number"]}'), 200).value, old)
        checked(self.workshop.deliver(self.workshop.material('B')), 200)
        self.assertEqual(checked(self.workshop.freeze(), 201).value['number'], 'P2')

    def test_unpainted_cell(self):
        checked(self.source.edit('B', {'blue': 1}), 201)
        checked(self.source.edit('C', {'black': 1}), 201)
        self.workshop.take_over()
        failure = checked(self.workshop.freeze(), 409).value
        self.assertEqual(failure['review']['missing'], ['A'])
        self.assertEqual(failure['review']['pending'], [])
        self.assertNotIn('number', failure)
        self.assertEqual(self.source.request('/proofs/P1').status, 404)
        checked(self.target.edit('A', {'black': 1}), 201)
        first = checked(self.workshop.freeze(), 201).value
        self.assertEqual(first['number'], 'P1')
        self.assertEqual(first['cells'][0]['rgb'], [0, 0, 0])
