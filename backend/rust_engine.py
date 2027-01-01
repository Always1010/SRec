"""Private rust-srec v0.9.4 adapter. Browsers never receive upstream API keys or URLs."""
from datetime import datetime
import os
import re
from pathlib import Path
from threading import Lock
import time

from fastapi import HTTPException
import httpx

from . import common

HOSTS = {'bilibili': 'https://live.bilibili.com/', 'douyin': 'https://live.douyin.com/'}
# The recorder selects a platform stream. Its label cannot guarantee the
# actual resolution, so the processor independently enforces the output cap.
BILI_QN = {tier: int(qn) for qn, tier in common.OLD_QUALITY.items()}
DOUYIN_LEVELS = {'360p': ['流畅', '标清', 'SD2'], '480p': ['高清', 'SD1'], '720p': ['超清', 'HD1'],
                 '1080p': ['蓝光', 'FULL_HD1'], 'source': ['原画', 'ORIGIN']}
config_lock = Lock()


def quality_order(value):
    """Try the requested tier, then the next larger, then smaller tiers."""
    tiers = list(BILI_QN)
    start = tiers.index(common.quality_name(value))
    return tiers[start:] + tiers[:start][::-1]


def enabled():
    mode = os.getenv('SREC_ENGINE', 'legacy')
    if mode not in ('legacy', 'rust-srec'):
        raise RuntimeError('未知 SREC_ENGINE')
    return mode == 'rust-srec'


def output_root(state=None):
    state = state or common.RUNTIME / 'rust-srec'
    return Path(os.getenv('SREC_OUTPUT', state / 'output'))


def request(method, path, *, body=None, params=None):
    try:
        key = (common.RUNTIME / 'rust-srec' / 'api.key').read_text().strip()
        port = int(os.getenv('SREC_PORT', '12555'))
        if not re.fullmatch('srec_[a-f0-9]{64}', key):
            raise ValueError
        with httpx.Client(base_url=f'http://127.0.0.1:{port}/api', timeout=15,
                          trust_env=False, headers={'Authorization': 'Bearer ' + key}) as client:
            r = client.request(method, path, json=body, params=params)
        if r.status_code in (401, 403):
            raise HTTPException(503, 'rust-srec 鉴权失败，请检查服务密钥')
        if r.status_code in (400, 404, 409, 422):
            raise HTTPException(409, 'rust-srec 未接受该操作，请检查直播间及配置')
        r.raise_for_status()
        value = r.json()
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (OSError, ValueError, httpx.HTTPError) as exc:
        raise HTTPException(503, '无法连接 rust-srec，请检查本机服务及配置') from exc


def get(path, **params):
    return request('GET', path, params=params)


def items(path, **params):
    offset = 0
    while True:
        page = get(path, limit=100, offset=offset, **params)
        rows = page['items']
        yield from rows
        offset += len(rows)
        if not rows or offset >= page['total']:
            return


def platform_for(streamer_id):
    with common.db() as c:
        row = c.execute('SELECT platform FROM rust_rooms WHERE id=?', (streamer_id,)).fetchone()
        return row['platform'] if row else None


def canonical(platform, rid):
    pattern = {'bilibili': r'[1-9][0-9]{0,9}', 'douyin': r'[A-Za-z0-9_.-]{1,64}'}.get(platform)
    if not pattern or not re.fullmatch(pattern, str(rid)) or rid in ('.', '..'):
        raise HTTPException(422, '仅支持 B 站和抖音直播间')
    return HOSTS[platform] + str(rid)


def probe(platform, rid):
    data = request('POST', '/parse/metadata', body={'url': canonical(platform, rid)})
    if not data.get('success'):
        raise HTTPException(502, '无法确认直播间状态，请检查平台链接或稍后重试')
    return data


def config(platform, quality, danmaku):
    value = {'record_danmu': bool(danmaku)}
    if platform == 'bilibili':
        value['platform_extras'] = {'quality': BILI_QN[quality]}
    else:
        value['stream_selection_config'] = {
            'preferred_qualities': [name for q in quality_order(quality) for name in DOUYIN_LEVELS[q]]}
    return value


def bindings():
    with common.db() as c:
        return [dict(r) for r in c.execute('SELECT * FROM rust_rooms WHERE removed=0 ORDER BY rowid')]


def binding(platform, rid):
    canonical(platform, rid)
    with common.db() as c:
        row = c.execute('SELECT * FROM rust_rooms WHERE platform=? AND rid=? AND removed=0',
                        (platform, str(rid))).fetchone()
    if not row:
        raise HTTPException(404, '直播间不存在')
    return dict(row)


def _update(row, **fields):
    with common.db() as c:
        c.execute('UPDATE rust_rooms SET ' + ','.join(f'{key}=?' for key in fields) + ' WHERE id=?',
                  (*fields.values(), row['id']))


def _check(row, remote):
    if (remote.get('url') != canonical(row['platform'], row['rid'])
            or remote.get('platform_config_id') != 'platform-' + row['platform']):
        raise HTTPException(409, '引擎中的直播间与本地绑定不一致')


def add(platform, rid, *, name=None, auto=True, quality=None, danmaku=None, staged=False):
    url = canonical(platform, rid)
    with config_lock:
        if any(r['platform'] == platform and r['rid'] == str(rid) for r in bindings()):
            raise HTTPException(409, '已经在监控列表中')
        defaults = common.settings()
        inherit = quality is None
        quality = defaults['quality'] if inherit else common.quality_name(quality)
        danmaku = defaults['danmaku'] if danmaku is None else danmaku
        if not name:
            name = probe(platform, rid)['artist'] or str(rid)
        payload = dict(name=name, url=url, enabled=False,
                       streamer_specific_config=config(platform, quality, danmaku))
        # Create disabled first. Retry can adopt a pending disabled entry after a crash.
        remote = next((r for r in items('/streamers') if r['url'] == url), None)
        if remote:
            if remote['enabled']:
                raise HTTPException(409, '该房间已在引擎中独立启用，请先核对配置')
            remote = request('PUT', '/streamers/' + remote['id'], body=payload)
        else:
            remote = request('POST', '/streamers', body=payload)
        _check(dict(platform=platform, rid=rid), remote)
        with common.db() as c:
            c.execute('''INSERT INTO rust_rooms(id,platform,rid,auto,quality,inherit_quality,danmaku,mode)
                         VALUES(?,?,?,?,?,?,?,?)''',
                      (remote['id'], platform, str(rid), auto, quality, inherit, danmaku,
                       'staged' if staged else 'normal'))
        if auto and not staged:
            request('PUT', '/streamers/' + remote['id'], body={'enabled': True})
    return {'ok': True}


def edit(platform, rid, changes):
    with config_lock:
        row = binding(platform, rid)
        path = '/streamers/' + row['id']
        remote = get(path)
        _check(row, remote)
        if 'quality' in changes:
            inherit = changes['quality'] == 'default'
            changes = changes | dict(inherit_quality=inherit,
                quality=common.settings()['quality'] if inherit else common.quality_name(changes['quality']))
        values = row | changes
        patch = {}
        if 'auto' in changes:
            patch['enabled'] = changes['auto']
            changes['mode'] = 'normal'
        if changes.keys() & {'quality', 'danmaku'}:
            patch['streamer_specific_config'] = config(platform, values['quality'], values['danmaku'])
            changes['quality_pending'] = 0
        if patch:
            request('PUT', path, body=patch)
            _update(row, **changes)
    return {'ok': True}


def sync_quality(row):
    """Retry interrupted global updates without overwriting a newer room edit."""
    with config_lock:
        current = binding(row['platform'], row['rid'])
        if current['id'] != row['id'] or not current['quality_pending']:
            return
        path = '/streamers/' + current['id']
        _check(current, get(path))
        request('PUT', path, body={'streamer_specific_config': config(
            current['platform'], current['quality'], current['danmaku'])})
        _update(current, quality_pending=0)


def control(platform, rid, command):
    with config_lock:
        row = binding(platform, rid)
        path = '/streamers/' + row['id']
        _check(row, get(path))
        start = command == 'start'
        if start and not probe(platform, rid)['is_live']:
            raise HTTPException(409, '直播间尚未开播')
        mode = ('manual' if not row['auto'] else 'normal') if start else (
            'suppressed' if row['auto'] else 'normal')
        request('PUT', path, body={'enabled': start})
        _update(row, mode=mode, offline=0, checked=None, live=start)
    return {'ok': True}


def remove(platform, rid):
    with config_lock:
        row = binding(platform, rid)
        path = '/streamers/' + row['id']
        remote = get(path)
        _check(row, remote)
        if remote['group'] == 'live':
            raise HTTPException(409, '请先停止当前录制')
        for session in items('/sessions', streamer_id=row['id']):
            with common.db() as c:
                handed = c.execute('SELECT 1 FROM rust_segments WHERE session_id=?', (session['id'],)).fetchone()
            if not handed:
                raise HTTPException(409, '请等待录制分段完成交接后再移除')
        request('DELETE', path)
        _update(row, removed=1)
    return {'ok': True}


def _error(remote):
    if remote.get('credential_blocked'):
        return '账号认证异常，请检查录制引擎配置'
    if remote.get('unrecordable'):
        return '平台暂未提供可录制的直播流'
    if remote.get('danmu_down_since'):
        return '弹幕连接中断，正在重连'
    if remote.get('group') == 'attention':
        return {'NOT_FOUND': '找不到直播间', 'OUT_OF_SPACE': '录制空间不足',
                'TEMPORAL_DISABLED': '检查失败，稍后重试'}.get(remote['state'], '录制异常，请检查直播间')
    return ''


def rooms():
    upstream = {r['id']: r for r in items('/streamers')}
    active = {s['streamer_id']: s for s in items('/sessions', active_only=True) if not s['end_time']}
    result = []
    for row in bindings():
        rid, platform = row['rid'], row['platform']
        remote = upstream.get(row['id'])
        if not remote:
            raise HTTPException(503, '录制引擎中缺少已绑定的直播间，请核对引擎数据库')
        _check(row, remote)
        session = active.get(row['id'])
        history = get('/streamers/' + row['id'] + '/check-history', limit=1)['items']
        last = history[-1] if history and remote['enabled'] else {}
        recording = bool(session and remote['group'] == 'live')
        seconds, size = None, None
        if session:
            seconds = max(0, int(time.time() - datetime.fromisoformat(session['start_time']).timestamp()))
            size = session.get('total_size_bytes') or None
        result.append(dict(platform=platform, room_id=int(rid) if platform == 'bilibili' else rid,
                           name=remote['name'], title=(session or {}).get('title') or last.get('title') or row['title'],
                           auto=bool(row['auto']), quality=row['quality'], recording=recording,
                           inherit_quality=bool(row['inherit_quality']),
                           live=remote['group'] == 'live' if remote['enabled'] else bool(row['live']),
                           danmaku=bool(row['danmaku']), connected=False if remote.get('danmu_down_since') else None,
                           checked=last.get('checked_at') or row['checked'], avatar='', bytes=size,
                           recording_seconds=seconds, error=_error(remote) or
                           ('录制画质等待同步，将自动重试' if row['quality_pending'] else row['error'])))
    return result


def reconcile():
    """Keep a manual recording or a manual stop scoped to this broadcast only."""
    for row in bindings():
        if row['mode'] == 'staged':
            continue
        try:
            if row['quality_pending']:
                sync_quality(row)
            remote = get('/streamers/' + row['id'])
            _check(row, remote)
            if row['mode'] == 'normal' and row['auto']:
                if not remote['enabled']:
                    _update(row, error='引擎监控未开启，请重新开启自动录制')
                elif row['error']:
                    _update(row, error='')
                continue
            if row['checked'] and time.time() - datetime.fromisoformat(row['checked']).timestamp() < 40:
                continue
            status = probe(row['platform'], row['rid'])
            live = status['is_live']
            count = 0 if live else row['offline'] + 1
            fields = dict(live=live, title=status.get('title') or '', checked=common.now(), offline=count, error='')
            if count >= 2 and row['mode'] in ('manual', 'suppressed'):
                # Compare state again after the remote probe; a user may have changed it.
                with common.db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    current = c.execute('SELECT * FROM rust_rooms WHERE id=?', (row['id'],)).fetchone()
                    if not current or current['removed'] or current['mode'] != row['mode']:
                        continue
                    request('PUT', '/streamers/' + row['id'], body={'enabled': bool(row['auto'])})
                    c.execute("UPDATE rust_rooms SET mode='normal' WHERE id=?", (row['id'],))
            _update(row, **fields)
        except HTTPException:
            _update(row, error='无法确认本场状态，将自动重试')
