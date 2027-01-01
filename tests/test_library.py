from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend import common,library

class LibraryTest(TestCase):
    def test_seek_search_and_progress_after_reindex(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.multiple(common,ARCHIVE=root,RUNTIME=root,REC=root/'rec'),patch.object(library,'ARCHIVE',root):
                common.init()
                folder=root/'场次'
                folder.mkdir()
                info=dict(duration=80,segments=[dict(time=12,text='Redis 缓存击穿原理')],
                          danmaku=[dict(time=4,text='哪一种')])
                (folder/'info.json').write_text(common.encode(info))
                (folder/'视频.mp4').write_bytes(b'abcdefgh')
                meta=dict(id='v',owner='主播',title='算法',started_at=common.now(),room_id=1)
                library.publish(meta,folder,info,'processing')
                app=FastAPI()
                app.include_router(library.api)
                with TestClient(app) as client:
                    v='/api/videos/v'
                    src=client.get(v).json()['src']
                    res=client.get(src,headers={'Range':'bytes=2-4'})
                    self.assertEqual((res.status_code,res.content),(206,b'cde'))
                    client.patch(v,json={'favorite':True,'progress':34})
                    client.post('/api/notes',json=dict(video_id='v',time=6,text='要复习'))
                    library.publish(meta,folder,info,'ready')
                    self.assertEqual(client.get(v).json()['progress'],34)
                    for q in ['缓存','缓存击穿','redis 击穿','复习']:
                        self.assertEqual(len(client.get('/api/search',params={'q':q}).json()),1)
                    self.assertEqual(client.get('/api/search?q=哪种').json(),[])
                    self.assertEqual(client.get('/api/search?q=哪一种&danmaku=true').json()[0]['time'],4)
                    self.assertEqual(client.get('/media/v/info.json').status_code,404)

    def test_video_only_reindex_and_optional_materials(self):
        from backend import maintenance, queue
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.multiple(common,ARCHIVE=root,RUNTIME=root,REC=root/'rec'), \
                    patch.object(library,'ARCHIVE',root), patch.object(maintenance,'ARCHIVE',root):
                common.init()
                folder=root/'示例'/'合成场次'
                folder.mkdir(parents=True)
                key='a'*24
                meta=dict(id=key,owner='示例',title='合成场次',started_at=common.now(),room_id=1)
                info=dict(duration=80,width=640,height=360,transcribed=False,summarized=False)
                for name,data in [('场次.json',meta),('info.json',info)]:
                    (folder/name).write_text(common.encode(data))
                (folder/'视频.mp4').write_bytes(b'abcdefgh')
                (folder/'文稿.md').write_text('旧时间轴的文稿')
                self.assertEqual(maintenance.reindex(),1)
                self.assertEqual(library.detail(key)['width'],640)
                self.assertFalse(library.detail(key)['files']['transcript'])
                with common.db() as c:
                    c.execute("INSERT INTO jobs(id,status,originals_removed) VALUES (?,'done',1)",(key,))
                for mode in ['all','summary']:
                    with self.assertRaises(queue.HTTPException):
                        queue.retry(key,queue.Retry(mode=mode))
                queue.retry(key,queue.Retry(mode='subtitle'))
                self.assertEqual(queue.jobs()[0]['status'],'queued')
