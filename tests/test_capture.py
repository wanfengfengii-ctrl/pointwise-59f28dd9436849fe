from unittest.mock import patch

from tests import FilmTestCase, load_sample


class CaptureMarkTests(FilmTestCase):
    def _open_capture(self):
        edition = self.ok('publish', **load_sample())['edition_id']
        proof = self.ok('proof_preview', edition_id=edition, preset_guide='甲')['proof_id']
        result = self.ok('open', session_id=self.session, proof_id=proof, capture=True)
        self.assertEqual(result['capture_mode'], 'mark')
        self.assertTrue(result['capture'])
        return result

    def _show_two_openings(self):
        self.render(10, 'r10')
        first = self.show('r10', 's10')
        self.render(20, 'r20')
        second = self.show('r20', 's20')
        return first, second

    def test_open_publishes_single_service_mode_and_plain_sessions_stay_plain(self):
        opened = self._open_capture()
        plain = self.ok('open', session_id='普通场', proof_id=opened['proof_id'])
        self.assertNotIn('capture_mode', plain)
        self.fails('screen_frame', 'capture_disabled', 409, session_id='普通场')
        self.fails('capture_check', 'capture_disabled', 409,
                   session_id='普通场', capture_id='p', text='x', sample_tick=1, mark='mark-1')
        self.fails('open', 'request_conflict', 409,
                   session_id=self.session, proof_id=opened['proof_id'], capture=False)

    def test_marks_distinguish_same_text_shown_twice_and_late_report_keeps_origin(self):
        self._open_capture()
        first, second = self._show_two_openings()
        frame = self.ok('screen_frame', session_id=self.session)
        self.assertEqual(set(frame), {'session_id', 'text', 'mark'})
        self.assertEqual(frame['mark'], f'mark-{second["sequence"]}')
        mark1 = f'mark-{first["sequence"]}'
        receipt = self.ok('capture_check', session_id=self.session, capture_id='photo',
                          text='请跟我走', sample_tick=1, mark=mark1)
        self.assertEqual(
            receipt,
            {'session_id': self.session, 'capture_id': 'photo', 'show_id': 's10',
             'sequence': 1, 'edition_id': first['edition_id'], 'text': '请跟我走',
             'sample_tick': 1, 'mark': 'mark-1', 'window_id': None},
        )
        self.rig.restart()
        self.assertEqual(
            self.ok('capture_check', session_id=self.session, capture_id='photo',
                    text='请跟我走', sample_tick=1, mark=mark1),
            receipt,
        )

    def test_one_photo_per_session_rejects_second_photo_and_changed_params(self):
        self._open_capture()
        self._show_two_openings()
        self.ok('capture_check', session_id=self.session, capture_id='photo',
                text='请跟我走', sample_tick=1, mark='mark-1')
        self.fails('capture_check', 'request_conflict', 409, session_id=self.session,
                   capture_id='other', text='请跟我走', sample_tick=2, mark='mark-2')
        self.fails('capture_check', 'request_conflict', 409, session_id=self.session,
                   capture_id='photo', text='到西厅', sample_tick=1, mark='mark-1')
        self.fails('capture_check', 'request_conflict', 409, session_id=self.session,
                   capture_id='photo', text='请跟我走', sample_tick=2, mark='mark-1')
        self.fails('capture_check', 'request_conflict', 409, session_id=self.session,
                   capture_id='photo', text='请跟我走', sample_tick=1, mark='mark-2')

    def test_evidence_contradictions_and_unknown_marks_return_conflict(self):
        self._open_capture()
        self._show_two_openings()
        self.fails('capture_check', 'capture_mismatch', 409, session_id=self.session,
                   capture_id='p1', text='到西厅', sample_tick=1, mark='mark-1')
        self.fails('capture_check', 'capture_mismatch', 409, session_id=self.session,
                   capture_id='p2', text='请跟我走', sample_tick=1, mark='mark-99')
        self.fails('capture_check', 'invalid_capture_evidence', 400, session_id=self.session,
                   capture_id='p3', text='请跟我走', sample_tick=1, mark='mark-1', window_id='w')
        self.fails('capture_check', 'invalid_capture_evidence', 400, session_id=self.session,
                   capture_id='p4', text='请跟我走', sample_tick=1)
        self.fails('capture_window', 'capture_mode_mismatch', 400,
                   session_id=self.session, window_id='w1')

    def test_close_requires_capture_and_manifest_freezes_one_receipt(self):
        self._open_capture()
        self._show_two_openings()
        self.fails('close', 'capture_pending', 409,
                   session_id=self.session, request_id='h1')
        self.ok('capture_check', session_id=self.session, capture_id='photo',
                text='请跟我走', sample_tick=1, mark='mark-1')
        closed = self.close_show('h1')
        manifest = self.read_manifest(closed)
        self.assertEqual([line['request_id'] for line in manifest['lines']], ['s10', 's20'])
        self.assertEqual(len(manifest['capture']), 1)
        self.assertEqual(manifest['capture'][0]['show_id'], 's10')
        self.rig.restart()
        self.assertEqual(self.read_manifest(closed), manifest)

    def test_plain_session_manifest_has_no_capture_section(self):
        self.open_show()
        self.render(10, 'r10')
        self.show('r10', 's10')
        self.assertNotIn('capture', self.read_manifest(self.close_show()))


class CaptureWindowTests(FilmTestCase):
    def setUp(self):
        super().setUp()
        for target in ('common.CAPTURE_MODE', 'screen.capture.CAPTURE_MODE'):
            patcher = patch(target, 'window')
            patcher.start()
            self.addCleanup(patcher.stop)

    def _open_window_mode(self):
        edition = self.ok('publish', **load_sample())['edition_id']
        proof = self.ok('proof_preview', edition_id=edition, preset_guide='甲')['proof_id']
        result = self.ok('open', session_id=self.session, proof_id=proof, capture=True)
        self.assertEqual(result['capture_mode'], 'window')
        return result

    def test_two_tick_window_end_gate_and_replay(self):
        self._open_window_mode()
        self.render(10, 'r10')
        self.show('r10', 's10')
        self.assertEqual(
            self.ok('screen_frame', session_id=self.session),
            {'session_id': self.session, 'text': '请跟我走'},
        )
        self.rig.set_tick(5)
        window = self.ok('capture_window', session_id=self.session, window_id='w1')
        self.assertEqual((window['start_tick'], window['end_tick']), (5, 7))
        payload = {'session_id': self.session, 'capture_id': 'photo',
                   'text': '请跟我走', 'sample_tick': 5, 'window_id': 'w1'}
        self.rig.set_tick(6)
        self.fails('capture_check', 'capture_mismatch', 409, **payload)
        self.rig.set_tick(7)
        receipt = self.ok('capture_check', **payload)
        self.assertEqual((receipt['show_id'], receipt['sequence'], receipt['mark']),
                         ('s10', 1, None))
        self.rig.set_tick(42)
        self.assertEqual(self.ok('capture_check', **payload), receipt)

    def test_one_active_window_and_out_of_window_samples_reject(self):
        self._open_window_mode()
        self.render(10, 'r10')
        self.show('r10', 's10')
        self.rig.set_tick(5)
        self.ok('capture_window', session_id=self.session, window_id='w1')
        self.rig.set_tick(6)
        self.fails('capture_window', 'window_active', 409,
                   session_id=self.session, window_id='w2')
        self.rig.set_tick(7)
        second = self.ok('capture_window', session_id=self.session, window_id='w2')
        self.assertEqual((second['start_tick'], second['end_tick']), (7, 9))
        self.rig.set_tick(9)
        self.fails('capture_check', 'capture_mismatch', 409, session_id=self.session,
                   capture_id='p', text='请跟我走', sample_tick=6, window_id='w2')
        self.fails('capture_check', 'capture_mismatch', 409, session_id=self.session,
                   capture_id='p', text='请跟我走', sample_tick=8, window_id='w1')
        self.fails('capture_check', 'capture_mode_mismatch', 400, session_id=self.session,
                   capture_id='p', text='请跟我走', sample_tick=8, mark='mark-1')
        self.ok('capture_check', session_id=self.session, capture_id='photo',
                text='请跟我走', sample_tick=8, window_id='w2')
        self.fails('capture_check', 'request_conflict', 409, session_id=self.session,
                   capture_id='photo2', text='请跟我走', sample_tick=8, window_id='w2')

    def test_sample_tick_inside_window_identifies_visible_show_by_clock(self):
        self._open_window_mode()
        self.render(10, 'r10')
        self.show('r10', 's10')
        self.rig.set_tick(5)
        self.ok('capture_window', session_id=self.session, window_id='w1')
        self.rig.set_tick(7)
        # 第 7 拍切到 s20；第 8 拍在新窗内取样应核到 s20。
        self.render(20, 'r20')
        self.show('r20', 's20')
        self.rig.set_tick(8)
        self.ok('capture_window', session_id=self.session, window_id='w2')
        self.rig.set_tick(10)
        receipt = self.ok('capture_check', session_id=self.session, capture_id='photo',
                          text='请跟我走', sample_tick=8, window_id='w2')
        self.assertEqual((receipt['show_id'], receipt['sequence']), ('s20', 2))
