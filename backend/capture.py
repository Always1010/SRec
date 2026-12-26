"""One independent polling loop per subscribed Douyin room, owned by the web service."""
import asyncio
import logging
import subprocess
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime
from threading import Event, Thread
from urllib.parse import urljoin

import httpx
from fastapi import HTTPException

from . import douyin
from .common import BIN, REC, TZ, db, now
from .queue import register

log = logging.getLogger(__name__)


def read(key):
    with db() as c:
        return c.execute('SELECT * FROM douyin_rooms WHERE id=?', (key,)).fetchone()


def refresh(key, info):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        room = c.execute('SELECT * FROM douyin_rooms WHERE id=?', (key,)).fetchone()
        if not room:
            return
        if info.uid != room['uid']:
            raise HTTPException(409, '抖音号对应的账号已变化，已暂停录制，请重新确认')
        c.execute("""UPDATE douyin_rooms SET name=?,title=?,live=?,session=?,error='',checked=?
                     WHERE id=?""", (info.name, info.title, info.live, info.session, now(), key))
        if (info.live and room['suppressed'] != info.session
                and (room['auto'] or room['manual'] == info.session)):
            url = douyin.stream_url(info.streams, room['quality'])
            c.execute('UPDATE douyin_rooms SET recording=1 WHERE id=?', (key,))
            return url


@contextmanager
def open_stream(url):
    headers = {'User-Agent': douyin.UA, 'Referer': douyin.BASE}
    # The platform delegates delivery to regional edge hosts. Validate every hop.
    for _ in range(4):
        url = douyin.media_url(url)
        if not url:
            break
        with httpx.stream('GET', url, headers=headers, timeout=12, trust_env=False) as response:
            if response.is_redirect and response.headers.get('location'):
                url = urljoin(url, response.headers['location'])
                continue
            response.raise_for_status()
            yield response
            return
    raise HTTPException(502, '抖音视频流跳转异常，将自动重试')


def record(key, info, url, stop):
    # Only the HTTP client sees temporary stream credentials. FFmpeg reads FLV on stdin
    # and writes a seekable file with timestamps and duration for the existing processor.
    started = datetime.now(TZ)
    path = f'douyin-{key}/' + started.strftime('%Y%m%d-%H%M%S-%f.flv')
    source = REC / path
    source.parent.mkdir(exist_ok=True)
    if source.parent.is_symlink():
        raise ValueError('无效录制目录')
    session = f'douyin-{key}-{info.session}'
    args = (path, session, -key, info.name, info.title, started.isoformat())
    registered = False
    with open_stream(url) as response:
        proc = subprocess.Popen([BIN / 'ffmpeg', '-nostdin', '-loglevel', 'error', '-n',
            '-protocol_whitelist', 'pipe', '-f', 'flv', '-i', 'pipe:0', '-map', '0:v:0',
            '-map', '0:a:0', '-c', 'copy', '-flush_packets', '1', source],
            stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            check = 0
            for chunk in response.iter_bytes(64 * 1024):
                if stop.is_set():
                    break
                if time.monotonic() >= check:
                    room = read(key)
                    if not room or room['suppressed'] == info.session:
                        break
                    check = time.monotonic() + 1
                proc.stdin.write(chunk)
                if not registered and source.exists() and source.stat().st_size:
                    register(*args, False)
                    registered = True
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            try:
                proc.wait(8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            if source.exists() and source.stat().st_size:
                register(*args, True)
            elif not registered:
                source.unlink(missing_ok=True)
    if proc.returncode or not source.exists():
        raise HTTPException(502, '视频流中断或没有音视频数据，将自动重试')


def poll(key, stop):
    while not stop.is_set():
        room = read(key)
        if not room:
            return
        delay = 45
        error = ''
        try:
            info = douyin.lookup(room['web_id'])
            if stop.is_set():
                return
            url = refresh(key, info)
            if url:
                record(key, info, url, stop)
                delay = 5
        except HTTPException as exc:
            error = exc.detail
        except (OSError, httpx.HTTPError, ValueError):
            error = '抖音录制失败，请检查网络和磁盘，将自动重试'
        except Exception:
            log.exception('抖音监控异常，稍后重试')
            error = '监控异常，将自动重试'
        finally:
            with db() as c:
                c.execute('UPDATE douyin_rooms SET recording=0,error=? WHERE id=?', (error, key))
        # Start manual recordings promptly and exit after removal.
        for _ in range(delay):
            if stop.wait(1):
                return
            latest = read(key)
            if not latest:
                return
            if latest['manual'] != room['manual'] or latest['auto'] != room['auto']:
                break


@asynccontextmanager
async def monitor():
    stop = Event()
    threads = {}
    with db() as c:
        c.execute("UPDATE douyin_rooms SET recording=0,live=0,error='正在检查直播状态'")

    async def supervise():
        while True:
            with db() as c:
                keys = [row[0] for row in c.execute('SELECT id FROM douyin_rooms')]
            for key in keys:
                if key not in threads or not threads[key].is_alive():
                    threads[key] = Thread(target=poll, args=(key, stop), daemon=True)
                    threads[key].start()
            for key in set(threads) - set(keys):
                if not threads[key].is_alive():
                    del threads[key]
            await asyncio.sleep(2)

    task = asyncio.create_task(supervise())
    try:
        yield
    finally:
        stop.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.gather(*(asyncio.to_thread(thread.join, 25) for thread in threads.values()))
