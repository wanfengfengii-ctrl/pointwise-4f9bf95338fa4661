import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.http_fixture import Workshop, WorkshopCase, checked, report

SAMPLE = Path(__file__).resolve().parents[1] / 'resample-sample.json'


class _ResampleCase(WorkshopCase):
    sample = SAMPLE

    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.workshop = self.enterContext(Workshop(self.directory, self.sample))


class ResampleTests(_ResampleCase):
    def setUp(self):
        super().setUp()
        self.proof = self._freeze_sample()

    def _freeze_sample(self):
        for cell in ('A', 'B', 'C'):
            checked(self.workshop.source.edit(cell, {'black': 2, 'blue': 1}), 201)
        checked(self.workshop.declare(('B',)), 200)
        checked(self.workshop.deliver(self.workshop.material('B')), 200)
        return checked(self.workshop.freeze(), 201).value

    def _open(self, stock, jia_base, yi_base, jia_cell='A', yi_cell='B'):
        return self.workshop.source.request('/resample-rounds', data={
            'proof': self.proof['number'],
            'cups': {'jia': {'cell': jia_cell, 'base': jia_base},
                     'yi': {'cell': yi_cell, 'base': yi_base}},
            'stock': stock,
        })

    def _mix(self, client, round_number, operation, add):
        return client.request(f'/resample-rounds/{round_number}/mixes', data={
            'desk': 'jia' if client is self.workshop.source else 'yi',
            'operation': operation, 'add': add,
        })

    def test_first_sample_round(self):
        opened = checked(self._open({'black': 1, 'blue': 1, 'pale': 3},
                                    {'black': 1}, {'pale': 1}), 201).value
        self.assertEqual(opened['policy'], 'fixed')
        self.assertEqual(opened['issued'], {'jia': {'pale': 2}, 'yi': {'black': 1, 'pale': 1}})
        self.assertEqual(opened['remaining'], {'black': 1, 'blue': 1, 'pale': 3})
        self.assertIsNone(opened['cups']['jia']['actual'])
        self.assertEqual(opened['cups']['jia']['allowed'], [{'pale': 2}])
        self.assertEqual(opened['cups']['yi']['allowed'], [{'black': 1, 'pale': 1}])
        number = opened['round']

        wrong = self._mix(self.workshop.source, number, 'J1', {'black': 1, 'blue': 1})
        self.assertEqual(wrong.status, 409)
        self.assertEqual(self.workshop.source.request(f'/resample-rounds/{number}').value['remaining'],
                         {'black': 1, 'blue': 1, 'pale': 3})

        first = checked(self._mix(self.workshop.source, number, 'J1', {'pale': 2}), 201).value
        self.assertEqual(first['cell'], 'A')
        self.assertEqual(first['add'], {'pale': 2})
        self.assertEqual(first['rgb'], [0, 0, 60])
        status = self.workshop.source.request(f'/resample-rounds/{number}').value
        self.assertEqual(status['remaining'], {'black': 1, 'blue': 1, 'pale': 1})
        self.assertEqual(status['cups']['jia']['allowed'], [])
        self.assertEqual(status['cups']['yi']['allowed'], [{'black': 1, 'pale': 1}])

        replay = checked(self._mix(self.workshop.source, number, 'J1', {'pale': 2}), 200).value
        self.assertEqual(replay, first)

        second = checked(self._mix(self.workshop.target, number, 'Y1', {'black': 1, 'pale': 1}), 201).value
        self.assertEqual(second['rgb'], [0, 0, 60])
        status = self.workshop.source.request(f'/resample-rounds/{number}').value
        self.assertEqual(status['remaining'], {'black': 0, 'blue': 1, 'pale': 0})

        early = self.workshop.source.request('/resamples', data={'round': number})
        self.assertEqual(early.status, 201)
        signed = early.value
        self.assertEqual(signed['number'], 'S1')
        self.assertEqual(signed['proof'], self.proof['number'])
        self.assertEqual(signed['remaining'], {'black': 0, 'blue': 1, 'pale': 0})
        self.assertEqual(signed['cups']['jia']['origin'], self.proof['cells'][0]['origin'])
        self.assertEqual(signed['cups']['yi']['origin'], self.proof['cells'][1]['origin'])
        self.assertEqual(signed['cups']['jia']['actual']['add'], {'pale': 2})
        self.assertEqual(signed['cups']['yi']['actual']['add'], {'black': 1, 'pale': 1})
        replay_sign = self.workshop.target.request('/resamples', data={'round': number})
        self.assertEqual(replay_sign.status, 200)
        self.assertEqual(replay_sign.value, signed)
        read = checked(self.workshop.target.request('/resamples/S1'), 200).value
        self.assertEqual(read, signed)
        self.assertEqual(self.workshop.target.request('/resamples/S9').status, 404)
        self.assertEqual(self.workshop.source.request(f'/resample-rounds/{number}').value['resample'], 'S1')

    def test_second_sample_round(self):
        opened = checked(self._open({'black': 1, 'blue': 1, 'pale': 3},
                                    {'black': 1}, {'black': 1}), 201).value
        self.assertEqual(opened['policy'], 'flexible')
        self.assertEqual(opened['cups']['jia']['allowed'], [{'black': 1, 'blue': 1}, {'pale': 2}])
        self.assertEqual(opened['cups']['yi']['allowed'], [{'black': 1, 'blue': 1}, {'pale': 2}])
        number = opened['round']
        checked(self._mix(self.workshop.source, number, 'J2', {'pale': 2}), 201)
        done = checked(self._mix(self.workshop.target, number, 'Y2', {'blue': 1, 'black': 1}), 201).value
        self.assertEqual(done['add'], {'blue': 1, 'black': 1})
        signed = checked(self.workshop.source.request('/resamples', data={'round': number}), 201).value
        self.assertEqual(signed['remaining'], {'black': 0, 'blue': 0, 'pale': 1})

    def test_no_shared_patch(self):
        though = self._open({'black': 1, 'blue': 1, 'pale': 3}, {'pale': 1}, {'pale': 1})
        self.assertEqual(though.status, 409)
        self.assertNotIn('round', though.value)

    def test_misplaced_cup_and_non_adjacent(self):
        wrong_desk = self._open({'pale': 3}, {'black': 1}, {'pale': 1}, jia_cell='B', yi_cell='A')
        self.assertEqual(wrong_desk.status, 409)
        apart = self._open({'pale': 3}, {'black': 1}, {'pale': 1}, jia_cell='A', yi_cell='C')
        self.assertEqual(apart.status, 409)
        unknown = self.workshop.source.request('/resample-rounds', data={
            'proof': 'P999', 'cups': {'jia': {'cell': 'A', 'base': {'black': 1}},
                                      'yi': {'cell': 'B', 'base': {'pale': 1}}},
            'stock': {'pale': 3}})
        self.assertEqual(unknown.status, 404)
        self.assertEqual(self.workshop.source.request('/resample-rounds', data={
            'proof': self.proof['number'], 'cups': {'jia': {'cell': 'A', 'base': {}}},
            'stock': {'pale': 3}}).status, 422)

    def test_signing_needs_both_cups(self):
        opened = checked(self._open({'black': 1, 'blue': 1, 'pale': 3},
                                    {'black': 1}, {'pale': 1}), 201).value
        number = opened['round']
        self.assertEqual(self.workshop.source.request('/resamples', data={'round': number}).status, 409)
        checked(self._mix(self.workshop.source, number, 'J1', {'pale': 2}), 201)
        self.assertEqual(self.workshop.source.request('/resamples', data={'round': number}).status, 409)
        self.assertEqual(self.workshop.target.request('/resamples', data={'round': 'R99'}).status, 404)

    def test_mix_rules(self):
        opened = checked(self._open({'black': 1, 'blue': 1, 'pale': 3},
                                    {'black': 1}, {'pale': 1}), 201).value
        number = opened['round']
        crossed = self.workshop.target.request(f'/resample-rounds/{number}/mixes', data={
            'desk': 'jia', 'operation': 'X', 'add': {'pale': 2}})
        self.assertEqual(crossed.status, 409)
        self.assertIsNone(self.workshop.source.request(f'/resample-rounds/{number}').value['cups']['jia']['actual'])
        wrong_color = self._mix(self.workshop.source, number, 'J1', {'pale': 1})
        self.assertEqual(wrong_color.status, 409)
        self.assertEqual(self.workshop.source.request(f'/resample-rounds/{number}').value['remaining'],
                         {'black': 1, 'blue': 1, 'pale': 3})
        checked(self._mix(self.workshop.source, number, 'J1', {'pale': 2}), 201)
        again = self._mix(self.workshop.source, number, 'J2', {'pale': 2})
        self.assertEqual(again.status, 409)

    def test_html_pages(self):
        opened = checked(self._open({'black': 1, 'blue': 1, 'pale': 3},
                                    {'black': 1}, {'pale': 1}), 201).value
        number = opened['round']
        page = checked(self.workshop.source.request(f'/resample-rounds/{number}', html=True), 200).text
        self.assertIn('固定发定', page)
        self.assertIn('已发定补料', page)
        self.assertIn('data-allowed="1"', page)
        self.assertIn('实投 pale×2', page)
        proof_page = checked(self.workshop.source.request(f'/proofs/{self.proof["number"]}', html=True), 200
                             ).text
        self.assertIn(f'/resample-rounds/{number}', proof_page)

    def test_empty_add_counts_as_mix(self):
        opened = checked(self._open({'pale': 1}, {'black': 2, 'blue': 1}, {'black': 2, 'blue': 1}), 201)
        self.assertEqual(opened.value['policy'], 'fixed')
        number = opened.value['round']
        checked(self._mix(self.workshop.source, number, 'J0', {}), 201)
        status = self.workshop.source.request(f'/resample-rounds/{number}').value
        self.assertEqual(status['cups']['jia']['actual']['add'], {})
        replay = self._mix(self.workshop.source, number, 'J0', {})
        self.assertEqual(replay.status, 200)

    def test_restart_keeps_round(self):
        opened = checked(self._open({'black': 1, 'blue': 1, 'pale': 3},
                                    {'black': 1}, {'pale': 1}), 201).value
        number = opened['round']
        checked(self._mix(self.workshop.source, number, 'J1', {'pale': 2}), 201)
        before = self.workshop.source.request(f'/resample-rounds/{number}').value
        self.workshop.restart()
        self.assertEqual(self.workshop.source.request(f'/resample-rounds/{number}').value, before)
        same = self._mix(self.workshop.source, number, 'J1', {'pale': 2})
        self.assertEqual(same.status, 200)
