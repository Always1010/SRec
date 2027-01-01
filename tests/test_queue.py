from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from backend import common,queue

class QueueTest(TestCase):
    def test_events_and_recovery(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            rec=root/'rec'
            with patch.multiple(common,ARCHIVE=root,RUNTIME=root,REC=rec),patch.object(queue,'REC',rec):
                common.init()
                (rec/'123-示例主播').mkdir()
                for i in range(3):
                    p=f'123-示例主播/录制-123-20261225-10000{i}-000-直播.flv'
                    (rec/p).write_bytes(b'test')
                    if i==2: continue
                    for closed in (True,False,True):
                        queue.register(p,'session',123,'示例主播','直播',common.now(),closed)
                queue.scan({123},0)
                self.assertEqual(queue.jobs(),[])
                queue.scan(set(),0,qualities={123:'720p'})
                queue.scan(set(),0)
                self.assertEqual(len(queue.jobs()),2)
                with common.db() as c:
                    self.assertEqual({r['quality'] for r in c.execute('SELECT quality FROM jobs')},{'720p'})
                    self.assertEqual(c.execute('select count(*) from clips where closed=1').fetchone()[0],3)
