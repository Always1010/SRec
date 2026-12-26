from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

from backend import capture, common, douyin, queue, recorder


class DouyinTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.enterContext(patch.multiple(common, RUNTIME=root, REC=root / 'rec', ARCHIVE=root))
        self.enterContext(patch.object(queue, 'REC', root / 'rec'))
        common.init()
        self.info = douyin.Snapshot('test-id', '示例', '标题', True, 'one',
                                    {'SD2': 'http://test.douyincdn.com/stream.flv'})
        self.enterContext(patch.object(douyin, 'lookup', return_value=self.info))
        recorder.add(recorder.AddRoom(room='https://live.douyin.com/test_id?from=web'))

    def test_identity_and_controls(self):
        self.assertRaises(HTTPException, douyin.add, 'test_id')
        self.assertRaises(HTTPException, douyin.parse, 'https://live.douyin.com.example.org/123')
        self.assertRaises(HTTPException, douyin.stream_url, {'HD1': 'https://localhost/a'}, '80')
        self.assertEqual(capture.refresh(1, self.info), 'https://test.douyincdn.com/stream.flv')
        self.assertEqual(douyin.active(), {-1})
        self.assertRaises(HTTPException, douyin.remove, 'test_id')
        douyin.control('test_id', 'stop')
        self.assertIsNone(capture.refresh(1, self.info))
        from dataclasses import replace
        self.assertRaises(HTTPException, capture.refresh, 1, replace(self.info, uid='other'))
        self.assertTrue(capture.refresh(1, replace(self.info, session='two')))

    def test_independent_queue_when_bilibili_is_unavailable(self):
        with patch.object(recorder, 'gql', side_effect=HTTPException(503)):
            self.assertEqual(recorder.rooms()[0]['platform'], 'douyin')
        for key in (-1, 1):
            path = f'{key}/file.flv'
            (queue.REC / path).parent.mkdir()
            (queue.REC / path).write_bytes(b'example')
            queue.register(path, str(key), key, '示例', '标题', common.now(), True)
        queue.scan({-1}, 0, douyin_only=True)
        self.assertEqual(queue.jobs(), [])
        queue.scan(set(), 0, douyin_only=True)
        self.assertEqual([j['id'] for j in queue.jobs()], [queue.job_key('-1')])
