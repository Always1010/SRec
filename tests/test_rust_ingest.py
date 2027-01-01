import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from fastapi import HTTPException

from backend import common, library, queue, rust_engine, rust_ingest, worker
from processor.timeline import Timeline, process_danmaku


class RustIngestTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / 'upstream'
        self.output.mkdir()
        archive = self.root / 'archive'
        self.enterContext(patch.multiple(common, RUNTIME=self.root, REC=self.root / 'legacy', ARCHIVE=archive))
        self.enterContext(patch.multiple(worker, RUNTIME=self.root, REC=self.root / 'legacy', ARCHIVE=archive))
        self.enterContext(patch.object(library, 'ARCHIVE', archive))
        self.enterContext(patch.object(queue, 'REC', self.root / 'legacy'))
        self.enabled = self.enterContext(patch.object(rust_engine, 'enabled', return_value=True))
        self.enterContext(patch.dict('os.environ', SREC_OUTPUT=str(self.output)))
        self.enterContext(patch.object(rust_engine, 'platform_for', return_value='bilibili'))
        self.get = self.enterContext(patch.object(rust_engine, 'get', side_effect=self.api))
        common.init()
        self.sessions = [dict(id='synthetic-session', streamer_id='synthetic-streamer',
                              streamer_name='示例', title='合成场次', start_time='2020-01-01T00:00:00Z',
                              end_time='2020-01-01T01:00:00Z', is_live=False, output_count=2, danmu_count=2)]
        self.segments = []
        # File name ordering deliberately opposes segment_index ordering.
        self.add_segment('z-first.mp4', 0)
        self.add_segment('a-second.mkv', 1)
        self.segments.reverse()

    def add_segment(self, name, index, xml=True):
        source = self.output / name
        source.write_bytes(b'synthetic-' + str(index).encode())
        if xml:
            source.with_suffix('.xml').write_text('<i><d p="1,1,25,255">合成弹幕</d></i>', encoding='utf-8')
        self.segments.append(dict(id='segment-' + str(index), session_id='synthetic-session',
                                  segment_index=index, file_path=str(source), size_bytes=source.stat().st_size,
                                  completed_at='2020-01-01T01:00:00Z', persisted_at='2020-01-01T01:00:00Z'))

    def api(self, path, limit, offset):
        rows = self.sessions if path == '/sessions' else self.segments
        return dict(items=rows[offset:offset + limit], limit=limit, offset=offset)

    def queued(self):
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])
        rust_ingest.scan(quiet=0)
        return queue.jobs()[0]['id']

    def test_restart_recovery_order_and_engine_isolation(self):
        with common.db() as c:
            c.execute("""INSERT INTO rust_rooms(id,platform,rid,auto,quality,danmaku,mode)
                         VALUES('synthetic-streamer','bilibili','123',1,'720p',1,'normal')""")
        key = self.queued()
        # Reinitialization must preserve the accepted manifest and deduplication.
        common.init()
        rust_ingest.scan(quiet=0)
        self.assertEqual(len(queue.jobs()), 1)
        sources, xmls = rust_ingest.job_sources(key)
        self.assertEqual([p.name for p in sources], ['z-first.mp4', 'a-second.mkv'])
        self.assertEqual([p.name for p in xmls], ['z-first.xml', 'a-second.xml'])
        with common.db() as c:
            c.execute("INSERT INTO jobs(id,status,engine,started_at,owner,title) VALUES('old','queued','legacy',?,'示例','旧场次')", (common.now(),))
        job = worker.claim()
        self.assertEqual(job['id'], key)
        self.assertEqual(job['quality'], '720p')
        self.assertTrue(job['keep_original'])  # Recovered history predates the cleanup policy.
        self.assertEqual(job['started_at'], '2020-01-01T08:00:00+08:00')
        self.assertIsNone(worker.claim())
        self.enabled.return_value = False
        self.assertEqual(worker.claim()['id'], 'old')

    def test_video_and_xml_quiet_window_late_segment_retry(self):
        rust_ingest.scan(quiet=0)
        (self.output / 'z-first.xml').write_text('<i/>', encoding='utf-8')
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])
        rust_ingest.scan(quiet=0)
        key = queue.jobs()[0]['id']
        self.add_segment('third.ts', 2)
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs()[0]['status'], 'review')
        queue.retry(key, queue.Retry(mode='all'))
        rust_ingest.scan(quiet=0)
        rust_ingest.scan(quiet=0)
        self.assertEqual(len(rust_ingest.job_sources(key)[0]), 3)
        self.assertEqual(queue.jobs()[0]['status'], 'queued')

    def test_unsafe_or_incomplete_sessions_never_queue(self):
        outside = self.root / 'outside.mp4'
        outside.write_bytes(b'synthetic')
        self.segments[0]['file_path'] = str(outside)
        rust_ingest.scan(quiet=0)
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])
        self.segments[0]['file_path'] = str(self.output / 'a-second.mkv')
        link = self.output / 'link.mp4'
        link.symlink_to(outside)
        self.segments[0]['file_path'] = str(link)
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])
        self.segments[0]['file_path'] = str(self.output / 'a-second.mkv')
        self.segments[0]['segment_index'] = 3
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])

        with common.db() as c:
            c.execute("UPDATE jobs SET updated_at='2020-01-01T08:00:00+08:00'")
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs()[0]['status'], 'review')

    def test_full_segment_pagination(self):
        rows = [dict(self.segments[0], id='page-' + str(i)) for i in range(201)]
        self.segments = rows
        self.assertEqual(len(list(rust_ingest.pages('/sessions/synthetic-session/segments'))), 201)
        self.assertEqual([c.kwargs['offset'] for c in self.get.call_args_list], [0, 100, 200])

    def test_validated_archive_keeps_all_upstream_files_and_throttles_history(self):
        key = self.queued()
        job = worker.claim()
        originals = {p: p.read_bytes() for p in self.output.iterdir()}
        def process(sources, target, cfg, report, mode, xml_sources):
            if mode != 'all':
                self.assertEqual(sources, [])
                (target / '总结.md').write_text('重试总结', encoding='utf-8')
                return json.loads((target / 'info.json').read_text())
            timeline = Timeline([5000] * len(sources), [], 8000, 1000)
            messages = process_danmaku(sources, target, timeline, xml_sources=xml_sources)
            for name in ('视频.mp4', '视频.srt', '文稿.md', '总结.md'):
                (target / name).write_bytes(b'synthetic-deliverable')
            info = dict(duration=10, danmaku=messages, segments=[], summary='', tags=[])
            (target / 'info.json').write_text(common.encode(info), encoding='utf-8')
            return info
        with patch('processor.process', process):
            worker.execute(job)
        self.assertEqual(queue.jobs()[0]['status'], 'done')
        for path, content in originals.items():
            self.assertEqual(path.read_bytes(), content)
        folder = worker.ARCHIVE / job['folder']
        self.assertEqual((folder / '原始弹幕/0001.xml').read_bytes(), originals[self.output / 'z-first.xml'])
        self.assertEqual(json.loads((folder / '来源.json').read_text())['engine'], 'rust-srec')
        self.get.reset_mock()
        rust_ingest.scan(quiet=0)
        self.assertEqual([c.args[0] for c in self.get.call_args_list], ['/sessions'])
        # Video changes are detected even if the session remains in API history.
        (self.output / 'z-first.mp4').write_bytes(b'changed')
        self.assertRaises(ValueError, rust_ingest.job_sources, key)
        self.enabled.return_value = False
        self.assertRaises(HTTPException, queue.retry, key, queue.Retry(mode='all'))
        queue.retry(key, queue.Retry(mode='summary'))
        self.get.reset_mock()
        with patch('processor.process', process), patch.object(worker, 'bili_rooms', side_effect=AssertionError('old service accessed')):
            worker.execute(worker.claim())
        self.get.assert_not_called()
        self.assertEqual((folder / '视频.mp4').read_bytes(), b'synthetic-deliverable')
        # The same published-video retry also works for a legacy archive while
        # rust-srec is selected, even when untouched legacy raw files remain.
        raw = queue.REC / 'synthetic/old.flv'
        raw.parent.mkdir()
        raw.write_bytes(b'legacy-raw')
        with common.db() as c:
            c.execute("UPDATE jobs SET engine='legacy' WHERE id=?", (key,))
            c.execute('INSERT INTO clips(path,job_id,bytes) VALUES(?,?,?)', ('synthetic/old.flv', key, raw.stat().st_size))
        self.enabled.return_value = True
        self.assertRaises(HTTPException, queue.retry, key, queue.Retry(mode='all'))
        queue.retry(key, queue.Retry(mode='subtitle'))
        def legacy_process(sources, target, cfg, report, mode):
            return process(sources, target, cfg, report, mode, [])
        with patch('processor.process', legacy_process), patch.object(worker, 'bili_rooms', side_effect=AssertionError('old service accessed')):
            worker.execute(worker.claim())
        self.assertEqual(raw.read_bytes(), b'legacy-raw')
        self.get.assert_not_called()

    def test_known_danmaku_waits_for_xml_and_duplicate_pair_is_rejected(self):
        for xml in self.output.glob('*.xml'):
            xml.unlink()
        rust_ingest.scan(quiet=0)
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])
        (self.output / 'z-first.xml').write_text('<i/>')
        (self.output / 'z-first.mp4.xml').write_text('<i/>')
        rust_ingest.scan(quiet=0)
        self.assertEqual(queue.jobs(), [])

    def prepare_new_recording(self):
        # Mirror rust_setup's per-session directory and an enabled cleanup
        # policy that was in effect before this synthetic recording started.
        folder = self.output / self.sessions[0]['id']
        folder.mkdir()
        for segment in self.segments:
            path = Path(segment['file_path'])
            new = folder / path.name
            path.rename(new)
            path.with_suffix('.xml').rename(new.with_suffix('.xml'))
            segment['file_path'] = str(new)
        with common.db() as c:
            c.execute("UPDATE settings SET value='1' WHERE key='cleanup_since'")
            c.executemany("INSERT INTO settings VALUES(?, 'false')",
                          [('transcribe',), ('ai',), ('cut_silence',)])
        self.queued()
        job = worker.claim()
        self.assertFalse(job['keep_original'])
        return job

    def video_only(self, sources, target, cfg, report, mode, xml_sources):
        timeline = Timeline([5000] * len(sources), [], 8000, 1000)
        messages = process_danmaku(sources, target, timeline, xml_sources=xml_sources)
        (target / '视频.mp4').write_bytes(b'validated')
        info = dict(duration=10, danmaku=messages, segments=[], transcribed=False, summarized=False)
        (target / 'info.json').write_text(common.encode(info), encoding='utf-8')
        return info

    def test_video_only_cleanup_is_scoped_and_survives_rescan(self):
        job = self.prepare_new_recording()
        sources, xmls = rust_ingest.job_sources(job['id'])
        extra = sources[0].parent / 'untracked.mp4'
        extra.write_bytes(b'unrelated')
        with patch('processor.process', self.video_only):
            worker.execute(job)
        self.assertTrue(all(not p.exists() for p in sources))
        self.assertEqual(extra.read_bytes(), b'unrelated')
        self.assertTrue(all(p.exists() for p in xmls))
        self.assertTrue(queue.jobs()[0]['originals_removed'])
        with common.db() as c:
            c.execute("UPDATE rust_sessions SET checked_at=NULL")
        self.get.reset_mock()
        rust_ingest.scan(quiet=0)
        self.assertEqual([c.args[0] for c in self.get.call_args_list], ['/sessions'])
        self.assertEqual(queue.jobs()[0]['status'], 'done')
        self.assertRaises(HTTPException, queue.retry, job['id'])
        queue.retry(job['id'], queue.Retry(mode='subtitle'))

    def test_cleanup_aborts_on_failed_archive_or_late_segment(self):
        job = self.prepare_new_recording()
        sources, _ = rust_ingest.job_sources(job['id'])
        with patch('processor.process', self.video_only):
            with patch.object(worker, 'copy_atomic', side_effect=OSError('disk full')):
                self.assertRaises(OSError, worker.execute, job)
            self.assertTrue(all(p.is_file() for p in sources))
            self.add_segment('late.ts', 2)
            worker.execute(job)
        self.assertTrue(all(p.is_file() for p in sources))
        self.assertEqual(queue.jobs()[0]['status'], 'review')
        self.assertFalse(queue.jobs()[0]['originals_removed'])

    def test_switching_on_retention_protects_pending_job(self):
        job = self.prepare_new_recording()
        sources, _ = rust_ingest.job_sources(job['id'])
        with common.db() as c:
            c.execute("INSERT INTO settings VALUES('keep_original','true')")
        with patch('processor.process', self.video_only):
            worker.execute(job)
        self.assertTrue(all(p.is_file() for p in sources))
        self.assertFalse(queue.jobs()[0]['originals_removed'])
