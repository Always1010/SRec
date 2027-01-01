"""Douyin public live rooms. Keep account bindings and controls in the local DB."""
import re
import sqlite3
from dataclasses import dataclass
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, BeforeValidator, ConfigDict

from .common import OLD_QUALITY, db, now, settings
from . import rust_engine

api = APIRouter(prefix='/api/rooms/douyin')
BASE = 'https://live.douyin.com/'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
PARAMS = dict(aid=6383, app_name='douyin_web', live_id=1, device_platform='web',
              language='zh-CN', enter_from='web_live', cookie_enabled='true',
              browser_language='zh-CN', browser_platform='Win32', browser_name='Chrome',
              browser_version='131.0.0.0')
ROOM = re.compile(r'(?:(?:https?://)?live\.douyin\.com/)?([a-zA-Z0-9_.-]{1,64})/?(?:[?#].*)?', re.I)


def _legacy_quality(value):
    # Old browser tabs may still submit platform codes. Leave unknown inputs
    # to Literal validation instead of silently accepting a fallback quality.
    return OLD_QUALITY.get(value, value) if isinstance(value, str) else value


Quality = Annotated[Literal['360p', '480p', '720p', '1080p', 'source'], BeforeValidator(_legacy_quality)]
RoomQuality = Quality | Literal['default']


@dataclass(frozen=True)
class Snapshot:
    uid: str
    name: str
    title: str
    live: bool
    session: str
    streams: dict


def parse(value: str) -> str:
    match = ROOM.fullmatch(value.strip())
    if not match or match[1] in ('.', '..'):
        raise HTTPException(422, '请输入抖音号或 live.douyin.com 直播间链接')
    return match[1]


def lookup(web_id: str) -> Snapshot:
    try:
        with httpx.Client(timeout=6, trust_env=False, headers={'User-Agent': UA, 'Referer': BASE}) as client:
            # Obtain an anonymous session without downloading the entire home page.
            client.head(BASE)
            response = client.get(BASE + 'webcast/room/web/enter/', params=PARAMS | {'web_rid': web_id})
            response.raise_for_status()
            payload = response.json()
            if payload.get('status_code', 0) != 0:
                raise ValueError
            data = payload['data']
            user = data['user']
            room = data['data'][0]
            uid = user.get('id_str') or user['sec_uid']
            if not uid or not user['nickname'] or room['status'] not in (2, 4) or not room['id_str']:
                raise ValueError
            return Snapshot(uid, user['nickname'], room.get('title') or '', room['status'] == 2,
                            room['id_str'], (room.get('stream_url') or {}).get('flv_pull_url') or {})
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise HTTPException(502, '未能确认抖音直播间，请核对抖音号或直播间链接，稍后重试') from exc


def media_url(value):
    if not isinstance(value, str):
        return None
    try:
        url = httpx.URL(value)
    except httpx.InvalidURL:
        return None
    if (url.scheme in ('http', 'https') and not url.userinfo and url.port is None
            and url.host.endswith(('.douyincdn.com', '.douyin.com', '.bytecdn.cn', '.bytefcdnrd.com'))):
        return str(url.copy_with(scheme='https'))
    return None


def stream_url(streams: dict, quality: str) -> str:
    preferred = [rust_engine.DOUYIN_LEVELS[q][-1] for q in rust_engine.quality_order(quality)]
    for level in dict.fromkeys([*preferred, *streams]):
        url = media_url(streams.get(level))
        if url:
            return url
    raise HTTPException(502, '没有可用的抖音视频流，将自动重试')


def add(value: str):
    web_id = parse(value)
    info = lookup(web_id)
    try:
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute("""INSERT INTO douyin_rooms(web_id,uid,name,title,quality,inherit_quality,live,session,checked)
                         VALUES(?,?,?,?,?,1,?,?,?)""",
                      (web_id, info.uid, info.name, info.title, settings()['quality'], info.live, info.session, now()))
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, '已经在监控列表中') from exc
    return {'ok': True}


def rooms():
    with db() as c:
        return [dict(platform='douyin', room_id=r['web_id'], name=r['name'], title=r['title'],
                     auto=bool(r['auto']), quality=r['quality'], live=bool(r['live']),
                     inherit_quality=bool(r['inherit_quality']),
                     recording=bool(r['recording']), danmaku=False, avatar='', connected=False,
                     error=r['error'], checked=r['checked'])
                for r in c.execute('SELECT * FROM douyin_rooms ORDER BY id')]


def active():
    # Negative internal IDs keep the queue separate from positive Bilibili room numbers.
    with db() as c:
        return {-row[0] for row in c.execute('SELECT id FROM douyin_rooms WHERE recording=1')}


class Edit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    auto: bool | None = None
    quality: RoomQuality | None = None
    danmaku: bool | None = None


def current(c, web_id):
    c.execute('BEGIN IMMEDIATE')
    row = c.execute('SELECT * FROM douyin_rooms WHERE web_id=?', (web_id,)).fetchone()
    if not row:
        raise HTTPException(404, '直播间不存在')
    return row


@api.patch('/{web_id}')
def edit(web_id: str, data: Edit):
    if rust_engine.enabled():
        return rust_engine.edit('douyin', web_id, data.model_dump(exclude_none=True))
    if data.danmaku is not None:
        raise HTTPException(409, '旧版引擎不支持抖音弹幕')
    with db() as c:
        current(c, web_id)
        inherit = None if data.quality is None else data.quality == 'default'
        quality = settings()['quality'] if inherit else data.quality
        c.execute("""UPDATE douyin_rooms SET auto=coalesce(?,auto),quality=coalesce(?,quality),
                     inherit_quality=coalesce(?,inherit_quality) WHERE web_id=?""",
                  (data.auto, quality, inherit, web_id))
    return {'ok': True}


@api.delete('/{web_id}')
def remove(web_id: str):
    if rust_engine.enabled():
        return rust_engine.remove('douyin', web_id)
    with db() as c:
        if current(c, web_id)['recording']:
            raise HTTPException(409, '请先停止当前录制')
        c.execute('DELETE FROM douyin_rooms WHERE web_id=?', (web_id,))
    return {'ok': True}


@api.post('/{web_id}/{command}')
def control(web_id: str, command: Literal['start', 'stop']):
    if rust_engine.enabled():
        return rust_engine.control('douyin', web_id, command)
    with db() as c:
        room = current(c, web_id)
        if command == 'start' and not room['live']:
            raise HTTPException(409, '直播间尚未开播')
        # A manual stop suppresses auto-restart for this broadcast only.
        c.execute('UPDATE douyin_rooms SET manual=?, suppressed=? WHERE web_id=?',
                  (room['session'] if command == 'start' else '',
                   room['session'] if command == 'stop' else '', web_id))
    return {'ok': True}
