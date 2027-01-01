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
        self.assertEqual(len(recorder.rooms()), 2)
        self.remote['0']['url'] = 'https://www.huya.com/demo'
        with self.assertRaises(HTTPException):
            douyin.control('demo', 'start')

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
