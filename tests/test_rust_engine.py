from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

from backend import common, rust_engine as engine, recorder, douyin


class EngineTest(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(common, RUNTIME=root, REC=root/'rec', ARCHIVE=root/'archive'))
        self.enterContext(patch.object(engine, 'enabled', return_value=True))
        self.enterContext(patch.object(engine, 'request', side_effect=self.api))
        self.remote = {}
        self.live = True
        common.init()

    def api(self, method, path, *, params=None, body=None):
        if path == '/parse/metadata':
            return dict(success=True, artist='示例', title='示例场次', is_live=self.live)
        if path == '/streamers' and method == 'GET':
            return dict(items=list(self.remote.values()), total=len(self.remote))
        if path == '/streamers':
            key = str(len(self.remote))
            platform = 'douyin' if 'douyin.com' in body['url'] else 'bilibili'
            self.remote[key] = dict(body, id=key, group='waiting', platform_config_id='platform-'+platform)
            return self.remote[key]
        if path == '/sessions':
            return dict(items=[], total=0)
        if path.endswith('/check-history'):
            return dict(items=[])
        key = path.split('/')[-1]
        if method == 'PUT':
            self.remote[key].update(body)
        if method == 'DELETE':
            return self.remote.pop(key)
        return self.remote[key]

    def test_platform_boundary_and_settings(self):
        for url in ('https://live.douyin.com.invalid/a', 'https://www.huya.com/test', '../invalid'):
            with self.assertRaises(HTTPException):
                recorder.add(recorder.AddRoom(room=url, platform='douyin'))
        self.assertFalse(self.remote)
        recorder.add(recorder.AddRoom(room='https://live.douyin.com/demo?from=search'))
        recorder.add(recorder.AddRoom(room='123'))
        douyin.edit('demo', douyin.Edit(quality='250', danmaku=False))
        self.assertEqual(self.remote['0']['url'], 'https://live.douyin.com/demo')
        self.assertFalse(self.remote['0']['streamer_specific_config']['record_danmu'])
        self.assertEqual(self.remote['1']['streamer_specific_config']['platform_extras']['quality'], 80)
        self.assertEqual([(r['quality'], r['inherit_quality']) for r in recorder.rooms()],
                         [('720p', False), ('360p', True)])
        recorder.save(recorder.Preferences(quality='1080p'))
        self.assertEqual(self.remote['1']['streamer_specific_config']['platform_extras']['quality'], 400)
        self.assertEqual([r['quality'] for r in recorder.rooms()], ['720p', '1080p'])
        douyin.edit('demo', douyin.Edit(quality='default'))
        self.assertTrue(recorder.rooms()[0]['inherit_quality'])
        config = self.remote['0']['streamer_specific_config']
        self.assertFalse(config['record_danmu'])
        self.assertEqual(config['stream_selection_config']['preferred_qualities'][0], '蓝光')
        self.remote['0']['url'] = 'https://www.huya.com/demo'
        with self.assertRaises(HTTPException):
            douyin.control('demo', 'start')

    def test_quality_sync_recovers_and_respects_an_intervening_override(self):
        engine.add('bilibili', 123)
        engine.add('bilibili', 456)
        with patch.object(engine, 'request', side_effect=HTTPException(503)):
            recorder.save(recorder.Preferences(quality='source'))
        self.assertTrue(all(r['quality_pending'] for r in engine.bindings()))
        recorder.edit(456, recorder.EditRoom(quality='480p'))
        engine.reconcile()
        self.assertEqual([r['streamer_specific_config']['platform_extras']['quality']
                          for r in self.remote.values()], [10000, 150])
        self.assertFalse(any(r['quality_pending'] for r in engine.bindings()))

    def test_optional_processing_and_retention(self):
        recorder.save(recorder.Preferences(keep_original=True, cut_silence=False, transcribe=False))
        saved = common.settings()
        self.assertFalse(saved['ai'] or saved['transcribe'] or saved['cut_silence'])
        with self.assertRaises(HTTPException):
            recorder.save(recorder.Preferences(ai=True))
        with common.db() as c:
            c.execute("UPDATE settings SET value='1' WHERE key='cleanup_since'")
        before = common.now()
        saved = recorder.save(recorder.Preferences(keep_original=False, transcribe=True))
        self.assertFalse(saved['ai'])
        with common.db() as c:
            self.assertFalse(common.may_remove_originals(c, before))

    def test_stop_and_manual_override_only_last_one_broadcast(self):
        engine.add('douyin', 'demo')
        douyin.control('demo', 'stop')
        self.assertFalse(self.remote['0']['enabled'])
        engine.reconcile()
        self.assertFalse(self.remote['0']['enabled'])
        self.live = False
        for _ in range(2):
            engine._update(engine.bindings()[0], checked=None)
            engine.reconcile()
        self.assertTrue(self.remote['0']['enabled'])
        douyin.edit('demo', douyin.Edit(auto=False))
        self.live = True
        douyin.control('demo', 'start')
        self.assertTrue(self.remote['0']['enabled'])
        self.live = False
        for _ in range(2):
            engine._update(engine.bindings()[0], checked=None)
            engine.reconcile()
        self.assertFalse(self.remote['0']['enabled'])
        douyin.remove('demo')
        self.assertFalse(engine.bindings())
        self.assertEqual(engine.platform_for('0'), 'douyin')
