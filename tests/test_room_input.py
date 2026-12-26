from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

from backend import recorder, room_input


class RoomInputTest(TestCase):
    @patch('backend.common.init')
    @patch('backend.recorder.settings', return_value={'quality': '80', 'danmaku': True})
    @patch('backend.recorder.gql')
    def test_initialization_never_changes_subscriptions(self, gql, *_):
        recorder.initialize()
        self.assertEqual(gql.call_count, 1)
        self.assertIn('setConfig(', gql.call_args.args[0])
        self.assertNotIn('Room(', gql.call_args.args[0])

    @patch('backend.room_input.httpx.Client')
    def test_profile_lookup_is_explicit_and_does_not_fetch_user_links(self, client):
        get = client.return_value.__enter__.return_value.get
        self.assertEqual(room_input.resolve('123'), 123)
        self.assertEqual(room_input.resolve('https://live.bilibili.com/blanc/456?source=test'), 456)
        for invalid in ['https://space.bilibili.com.example.org/123', 'https://example.org/234', '0', '昵称']:
            with self.assertRaises(HTTPException):
                room_input.resolve(invalid)
        get.assert_not_called()
        get.return_value.json.return_value = {'code': 0, 'data': {'roomid': 456}}
        for text in ['UID:123', 'uid： 123', 'https://space.bilibili.com/123/video?tab=0',
                     'https://m.bilibili.com/space/123']:
            self.assertEqual(room_input.resolve(text), 456)
            self.assertEqual(get.call_args.kwargs['params'], {'mid':'123'})
        for result, status in [({'code':0,'data':{'roomStatus':0}},422), ({'code':-1},502)]:
            get.return_value.json.return_value = result
            with self.assertRaises(HTTPException) as raised:
                room_input.resolve('UID:123')
            self.assertEqual(raised.exception.status_code, status)

    @patch('backend.recorder.action')
    @patch('backend.recorder.gql')
    def test_multi_room_deduplication(self, gql, action):
        gql.return_value = {'rooms': [{'shortId': 12, 'roomConfig': {'roomId': 1234}}]}
        for text in ['12','1234']:
            with self.assertRaises(HTTPException) as raised:
                recorder.add(recorder.AddRoom(room=text))
            self.assertEqual(raised.exception.status_code,409)
        action.assert_not_called()
        recorder.add(recorder.AddRoom(room='5678'))
        action.assert_called_once_with('addRoom',5678)

    @patch('backend.recorder.settings', return_value={'quality': '80', 'danmaku': True})
    @patch('backend.recorder.gql')
    def test_check_time_is_per_room_and_survives_legacy_rollback(self, gql, _):
        def room(rid):
            return dict(name='', title='', streaming=False, recording=False, danmakuConnected=False,
                        roomConfig=dict(roomId=rid, autoRecord=True, optionalRecordingQuality={'hasValue': False},
                                        optionalRecordDanmaku={'hasValue': False}))

        gql.return_value = {'rooms': [dict(room(1), lastCheckedAt='2026-01-01T19:04:05.1234567+00:00'),
                                      dict(room(2), lastCheckedAt=None)]}
        self.assertEqual([r['checked'] for r in recorder.bili_rooms()], ['2026-01-02T03:04:05+08:00', None])
        self.assertIn('lastCheckedAt', gql.call_args.args[0])

        gql.side_effect = [HTTPException(409, "Cannot query field 'lastCheckedAt' on type 'RoomType'."),
                           {'rooms': [room(1)]}]
        self.assertIsNone(recorder.bili_rooms()[0]['checked'])
        self.assertNotIn('lastCheckedAt', gql.call_args.args[0])
