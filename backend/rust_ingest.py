"""Read-only rust-srec v0.9.4 session ingestion; no upstream delete operations.

Every sweep revisits all ended sessions. The persisted manifest doubles as a
quiet-window checkpoint and a restart-safe idempotency key. A changed manifest
after queuing is held for review instead of editing a published timeline.
"""
import hashlib
import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException

from .common import TZ, db, encode, may_remove_originals, now, quality_name, settings
from .queue import job_key
from . import rust_engine

log = logging.getLogger(__name__)
CONTAINERS = {'.flv', '.mp4', '.mkv', '.ts', '.m4v', '.mov', '.webm'}


def pages(path):
    """Segments have no total/has_more in 0.9.4; fetch through the short page."""
    offset = 0
    seen = set()
    for _ in range(10000):
        page = rust_engine.get(path, limit=100, offset=offset)
        items = page.get('items')
        limit = page.get('limit')
        if (not isinstance(items, list) or not isinstance(limit, int)
                or isinstance(limit, bool) or not 1 <= limit <= 100
                or page.get('offset') != offset or len(items) > limit):
            raise ValueError('rust-srec 分页格式不符合 v0.9.4')
        for item in items:
            identity = item.get('id') if isinstance(item, dict) else None
            if not isinstance(identity, str) or not identity or identity in seen:
                raise ValueError('rust-srec 分页重复或缺少记录 ID，等待下轮补漏')
            seen.add(identity)
            yield item
        offset += len(items)
        if len(items) < limit:
            return
    raise ValueError('rust-srec 分页超过安全上限')


def source_path(value):
    """Accept native absolute paths or paths relative to the shared output root."""
    root = rust_engine.output_root().resolve(strict=True)
    if not isinstance(value, str) or not value or (os.name != 'nt' and '\\' in value):
        raise ValueError('录播分段路径无效')
    raw = Path(value)
    if os.name == 'nt':
        # Rust canonicalization can return a verbatim drive path (\\?\C:\...).
        if raw.drive.startswith('\\\\?\\') and len(raw.drive) == 6 and raw.drive.endswith(':'):
            raw = Path(str(raw)[4:])
        parts = raw.parts[1:] if raw.anchor else raw.parts
        if (raw.anchor and not raw.is_absolute()) or any(
                ':' in part or part.endswith((' ', '.')) or Path(part).is_reserved() for part in parts):
            raise ValueError('录播分段路径无效')
    candidate = raw if raw.is_absolute() else root / raw
    if '..' in candidate.parts or not candidate.is_relative_to(root) or candidate == root:
        raise ValueError('录播分段不在 rust-srec 共享输出目录内')
    for part in [candidate, *candidate.parents]:
        if part == root:
            break
        if part.is_symlink() or part.is_junction():
            raise ValueError('录播分段不可通过符号链接访问')
    resolved = candidate.resolve(strict=True)
    if resolved != candidate or not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError('录播分段路径无效')
    return resolved


def fingerprint(path):
    stat = path.stat()
    if stat.st_size <= 0:
        raise ValueError('录播分段或弹幕尚为空')
    return [stat.st_size, stat.st_mtime_ns, stat.st_dev, stat.st_ino]


def xml_for(source):
    candidates = list(dict.fromkeys([source.with_suffix('.xml'), Path(str(source) + '.xml')]))
    existing = [p for p in candidates if p.exists() or p.is_symlink()]
    if len(existing) > 1:
        raise ValueError('分段存在多份同名弹幕，无法安全配对')
    return source_path(str(existing[0])) if existing else None


def manifest(session):
    sid = session['id']
    rows = list(pages('/sessions/' + quote(sid, safe='') + '/segments'))
    if not rows:
        raise ValueError('已结束场次尚无持久化分段')
    if any(r.get('session_id') != sid for r in rows):
        raise ValueError('分段所属场次不匹配')
    if any(type(r.get('segment_index')) is not int or r['segment_index'] < 0 for r in rows):
        raise ValueError('录播分段序号无效')
    rows.sort(key=lambda r: r['segment_index'])
    indices = [r['segment_index'] for r in rows]
    if indices[0] not in (0, 1) or indices != list(range(indices[0], indices[0] + len(rows))):
        raise ValueError('录播分段重复或不连续，等待补齐')
    segments, paths, xml_paths = [], set(), set()
    for row in rows:
        if not row.get('persisted_at'):
            raise ValueError('分段尚未持久化')
        source = source_path(row.get('file_path'))
        if source.suffix.lower() not in CONTAINERS or source in paths:
            raise ValueError('分段容器不支持或文件重复')
        paths.add(source)
        video_stat = fingerprint(source)
        if type(row.get('size_bytes')) is not int or row['size_bytes'] != video_stat[0]:
            raise ValueError('分段大小与 rust-srec 持久记录不一致')
        xml = xml_for(source)
        if xml and xml in xml_paths:
            raise ValueError('多个分段指向同一份弹幕，无法安全配对')
        if xml:
            xml_paths.add(xml)
        segments.append(dict(id=row['id'], index=row['segment_index'], path=str(source),
                             xml=str(xml) if xml else None, video=video_stat,
                             danmaku=fingerprint(xml) if xml else None,
                             completed_at=row.get('completed_at'), persisted_at=row['persisted_at']))
    if session.get('danmu_count') and not any(s['xml'] for s in segments):
        raise ValueError('场次包含弹幕但配对 XML 尚未生成')
    return dict(end_time=session['end_time'], output_count=session.get('output_count'),
                total_size_bytes=session.get('total_size_bytes'), segments=segments)


def _timestamp(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError('rust-srec 时间缺少时区')
    return stamp.timestamp()


def _observe(session, platform, quiet):
    sid = session['id']
    key = job_key('rust-srec:' + sid)
    started = datetime.fromtimestamp(_timestamp(session['start_time']), TZ).isoformat(timespec='seconds')
    ended = _timestamp(session['end_time'])
    streamer = session.get('streamer_id') or sid
    rid = int(hashlib.sha256(streamer.encode()).hexdigest()[:13], 16) or 1
    if platform == 'douyin':
        rid = -rid
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        room = c.execute('SELECT quality FROM rust_rooms WHERE id=?', (streamer,)).fetchone()
        quality = quality_name(room['quality']) if room else settings()['quality']
        c.execute("""INSERT OR IGNORE INTO jobs(id,room_id,title,owner,started_at,status,
          stage,progress,updated_at,engine,quality,keep_original)
          VALUES(?,?,?,?,?,'collecting','等待分段稳定',0,?,'rust-srec',?,?)""",
                  (key, rid, session.get('title') or '未命名直播',
                   session.get('streamer_name') or streamer, started, now(), quality,
                   not may_remove_originals(c, started)))
        c.execute('INSERT OR IGNORE INTO rust_sessions(id,job_id) VALUES(?,?)', (sid, key))
    snapshot = manifest(session)
    encoded = encode(snapshot)
    stamp = time.time()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        prior = c.execute('SELECT * FROM rust_sessions WHERE id=?', (sid,)).fetchone()
        job = c.execute('SELECT status FROM jobs WHERE id=?', (key,)).fetchone()
        if prior['snapshot'] != encoded:
            if job['status'] != 'collecting':
                c.execute("""UPDATE rust_sessions SET error='已入队场次出现新增或变化分段，原片保留，请人工检查',
                  checked_at=? WHERE id=?""", (now(), sid))
                if job['status'] != 'running':
                    c.execute("UPDATE jobs SET status='review',stage='场次发生变化',error=?,updated_at=? WHERE id=?",
                              ('分段在入队后变化，请检查原片', now(), key))
                return
            c.execute('UPDATE rust_sessions SET snapshot=?,stable_since=?,error=\'\',checked_at=? WHERE id=?',
                      (encoded, stamp, now(), sid))
            # Always require a second observation, including quiet=0 test sweeps.
            return
        c.execute("UPDATE rust_sessions SET error='',checked_at=? WHERE id=?", (now(), sid))
        times = [ended, prior['stable_since']]
        for segment in snapshot['segments']:
            times.extend([segment['video'][1] / 1e9, _timestamp(segment['persisted_at'])])
            if segment['completed_at']:
                times.append(_timestamp(segment['completed_at']))
            if segment['danmaku']:
                times.append(segment['danmaku'][1] / 1e9)
        if job['status'] != 'collecting' or stamp - max(times) < quiet:
            return
        c.execute('DELETE FROM rust_segments WHERE session_id=?', (sid,))
        for segment in snapshot['segments']:
            c.execute('INSERT INTO rust_segments VALUES(?,?,?,?,?,?)',
                      (sid, segment['id'], segment['index'], segment['path'], segment['xml'], encode(segment)))
        c.execute("UPDATE jobs SET status='queued',stage='等待处理',updated_at=? WHERE id=?", (now(), key))


def scan(quiet=100):
    if not rust_engine.enabled():
        return
    # Fetch the complete session list before touching checkpoints. A failed page
    # must not make an incomplete list look like a successful recovery sweep.
    sessions = list(pages('/sessions'))
    with db() as c:
        recent = {r['id'] for r in c.execute("""SELECT r.id,r.checked_at,j.originals_removed FROM rust_sessions r
          JOIN jobs j ON j.id=r.job_id WHERE j.originals_removed=1 OR (j.status='done' AND r.checked_at IS NOT NULL)""")
                  if r['originals_removed'] or time.time() - _timestamp(r['checked_at']) < 3600}
    for session in sessions:
        if not session.get('end_time') or session.get('is_live') is True:
            continue
        if session['id'] in recent:
            continue
        platform = rust_engine.platform_for(session.get('streamer_id') or '')
        if platform not in ('bilibili', 'douyin'):
            continue
        try:
            _observe(session, platform, quiet)
        except (OSError, ValueError, KeyError, TypeError, HTTPException) as exc:
            # Never expose filesystem paths or remote response bodies via the LAN API.
            message = str(exc)[:300] if isinstance(exc, ValueError) else '录制分段或弹幕暂时无法读取'
            with db() as c:
                c.execute('UPDATE rust_sessions SET error=?,stable_since=?,checked_at=? WHERE id=?',
                          (message, time.time(), now(), session['id']))
                # Transient errors can recover without intervention. Persistent failures
                # must appear in the jobs view rather than silently collecting forever.
                c.execute('''UPDATE jobs SET status='review',stage='录制文件交接异常',error=?,updated_at=?
                  WHERE id=(SELECT job_id FROM rust_sessions WHERE id=?) AND status='collecting'
                  AND unixepoch(updated_at) <= unixepoch('now')-3600''', (message, now(), session['id']))
            log.warning('rust-srec 场次暂未接入 %s: %s', session['id'], message)


def job_sources(key):
    """Validate the accepted immutable manifest, preserving segment_index order."""
    with db() as c:
        checkpoint = c.execute('SELECT error FROM rust_sessions WHERE job_id=?', (key,)).fetchone()
        if checkpoint and checkpoint['error']:
            raise ValueError('rust-srec 场次需要重新接入：' + checkpoint['error'])
        rows = c.execute('''SELECT s.* FROM rust_segments s JOIN rust_sessions r ON r.id=s.session_id
                            WHERE r.job_id=? ORDER BY s.segment_index''', (key,)).fetchall()
    sources, xmls = [], []
    for row in rows:
        accepted = json.loads(row['fingerprint'])
        source = source_path(row['path'])
        xml = source_path(row['xml_path']) if row['xml_path'] else None
        if (fingerprint(source) != accepted['video']
                or (fingerprint(xml) if xml else None) != accepted['danmaku']
                or xml_for(source) != xml):
            raise ValueError('rust-srec 原片或配对弹幕已发生变化，请人工检查')
        sources.append(source)
        xmls.append(xml)
    if not sources:
        raise ValueError('rust-srec 场次分段记录缺失')
    return sources, xmls


def confirm_cleanup(key, sources):
    """Recheck the engine's ended session immediately before removing local videos."""
    with db() as c:
        row = c.execute('SELECT id,snapshot FROM rust_sessions WHERE job_id=?', (key,)).fetchone()
    sid = row['id']
    root = rust_engine.output_root().resolve(strict=True)
    # The configured recorder writes to {session_id}/. Never remove inputs
    # imported from a different layout, even if they can be read for playback.
    if any(p.parent.parent != root or p.parent.name != sid for p in sources):
        raise ValueError('原片不在本场录制目录内')
    current = next((s for s in pages('/sessions') if s['id'] == sid), None)
    if (not current or current.get('is_live') or not current.get('end_time')
            or manifest(current) != json.loads(row['snapshot'])):
        raise ValueError('录制场次或分段发生变化')
