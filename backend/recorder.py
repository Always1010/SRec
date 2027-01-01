"""Two-platform recording API with a legacy GraphQL rollback path."""
from contextlib import nullcontext
from datetime import datetime
import re
import shutil
import sys
from threading import Lock
import time
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from processor.tools import executable
from .common import ARCHIVE, BIN, MODELS, TZ, db, encode, quality_name, settings
from .room_input import resolve
from . import douyin, rust_engine

api = APIRouter(prefix="/api")
_add_lock = Lock()
_save_lock = Lock()
URL = 'http://127.0.0.1:2356/graphql'
Quality = douyin.Quality

class Body(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

class Defaults(Body):
    quality: Quality | None = None
    danmaku: bool | None = None

class Preferences(Defaults):
    keep_original: bool | None = None
    cut_silence: bool | None = None
    transcribe: bool | None = None
    silence_db: float | None = Field(None,ge=-80,le=-10)
    silence_seconds: float | None = Field(None,ge=1,le=120)
    padding: float | None = Field(None,ge=0,le=10)
    speed: float | None = Field(None,ge=0.25,le=4)
    ai: bool | None = None
    paused: bool | None = None

class EditRoom(Defaults):
    quality: douyin.RoomQuality | None = None
    auto: bool | None = None

class AddRoom(Body):
    platform: Literal['bilibili', 'douyin'] = 'bilibili'
    room: str = Field(max_length=512)

def gql(query, **variables):
    try:
        with httpx.Client(timeout=12,trust_env=False) as client:
            r = client.post(URL,json=dict(query=query, variables=variables))
            r.raise_for_status()
            result = r.json()
    except (httpx.HTTPError,ValueError) as e:
        raise HTTPException(503,"录播姬连接失败，请检查本机录播服务") from e
    if result.get('errors'):
        raise HTTPException(409, str(result['errors'][0]['message'])[:180])
    return result['data']

def option(v):
    return {'hasValue':True, 'value':v}

def quality(q):
    return ','.join(codec+str(rust_engine.BILI_QN[tier])
                    for tier in rust_engine.quality_order(q) for codec in ('avc','hevc'))

def options(data):
    result = {}
    if 'auto' in data:
        result['autoRecord'] = data['auto']
    if 'quality' in data:
        result['optionalRecordingQuality'] = ({'hasValue': False, 'value': ''}
            if data['quality'] == 'default' else option(quality(data['quality'])))
    if 'danmaku' in data:
        result['optionalRecordDanmaku'] = option(data['danmaku'])
    return result

def configure(data):
    config = options(data)
    for k in ['RecordDanmakuRaw','RecordDanmakuSuperChat','RecordDanmakuGift',
              'RecordDanmakuGuard','SaveStreamCover']:
        config['optional'+k] = option(True)
    config.update(optionalCuttingNumber=option(60),optionalCuttingMode=option('BY_TIME'),
                  optionalWebHookUrlsV2=option('http://127.0.0.1:8787/internal/recorder'))
    gql('mutation($cfg:SetGlobalConfigType!){setConfig(config:$cfg){optionalRecordingQuality{value}}}',cfg=config)

def bili_rooms():
    query = """{rooms{name title recording streaming lastCheckedAt danmakuConnected roomConfig{
        roomId autoRecord optionalRecordingQuality{hasValue value} optionalRecordDanmaku{hasValue value}
    }}}"""
    try:
        result = gql(query)
    except HTTPException as exc:
        # Stock v2.20.0 can still manage rooms during a rollback.
        if exc.status_code != 409 or "Cannot query field 'lastCheckedAt'" not in exc.detail:
            raise
        result = gql(query.replace('lastCheckedAt ', ''))
    defaults = settings()
    items = []
    for room in result['rooms']:
        timestamp = room.get('lastCheckedAt')
        checked = datetime.fromisoformat(timestamp).astimezone(TZ).isoformat(timespec='seconds') if timestamp else None
        config = room['roomConfig']
        q, d = config['optionalRecordingQuality'], config['optionalRecordDanmaku']
        items.append(dict(platform='bilibili', checked=checked, room_id=config['roomId'], auto=config['autoRecord'],
            quality=quality_name(re.sub('[^0-9]','',q['value'].split(',')[0])) if q['hasValue'] else defaults['quality'],
            inherit_quality=not q['hasValue'],
            danmaku=d['value'] if d['hasValue'] else defaults['danmaku'],
            name=room['name'] or str(config['roomId']),title=room['title'] or '',
            live=room['streaming'],recording=room['recording'],avatar='',
            connected=room['danmakuConnected']))
    return items

@api.get('/rooms')
def rooms():
    if rust_engine.enabled():
        return rust_engine.rooms()
    try:
        items = bili_rooms()
    except HTTPException:
        # The two recorders are independent. /status reports the Bilibili outage.
        items = []
    return items + douyin.rooms()


def action(name, rid):
    if not 0 < rid <= 2147483647:
        raise HTTPException(422,'无效房间号')
    data = gql('mutation($id:Int!){'+name+'(roomId:$id'+
               (',autoRecord:true' if name=='addRoom' else '')+'){roomConfig{roomId}}}',id=rid)
    if data[name] is None:
        raise HTTPException(409,'直播间不存在或操作无效')
    return {'ok':True}

@api.post('/rooms')
def add(data:AddRoom):
    if data.platform == 'douyin' or re.match(r'^(?:https?://)?live\.douyin\.com/', data.room.strip(), re.I):
        if rust_engine.enabled():
            return rust_engine.add('douyin', douyin.parse(data.room))
        return douyin.add(data.room)
    rid = resolve(data.room)
    if rust_engine.enabled():
        return rust_engine.add('bilibili', rid)
    # Keep direct room IDs independent of the profile lookup service.
    with _add_lock:
        known = gql('{rooms{shortId roomConfig{roomId}}}')['rooms']
        if any(rid in (r['shortId'], r['roomConfig']['roomId']) for r in known):
            raise HTTPException(409,'已经在监控列表中')
        return action('addRoom',rid)

@api.patch('/rooms/{rid}')
def edit(rid:int,data:EditRoom):
    if rust_engine.enabled():
        return rust_engine.edit('bilibili', rid, data.model_dump(exclude_none=True))
    changed = options(data.model_dump(exclude_none=True))
    if changed:
        gql('mutation($id:Int!,$cfg:SetRoomConfigType!){setRoomConfig(roomId:$id,config:$cfg){roomConfig{roomId}}}',id=rid,cfg=changed)
    return {'ok':True}

@api.delete('/rooms/{rid}')
def remove(rid:int):
    if rust_engine.enabled():
        return rust_engine.remove('bilibili', rid)
    if any(r['room_id']==rid and r['recording'] for r in bili_rooms()):
        raise HTTPException(409,'请先停止当前录制')
    return action('removeRoom',rid)

@api.post('/rooms/{rid}/{command}')
def control(rid:int,command:Literal['start','stop']):
    if rust_engine.enabled():
        return rust_engine.control('bilibili', rid, command)
    if command=='start' and not any(r['room_id']==rid and r['live'] for r in bili_rooms()):
        raise HTTPException(409,'直播间尚未开播')
    return action(command+'Recording',rid)

@api.get('/settings')
def preferences():
    return settings()|dict(archive=str(ARCHIVE),model='Qwen2.5 1.5B Q4_K_M',whisper='Whisper Base 多语言')

@api.patch('/settings')
def save(data:Preferences):
    changes = data.model_dump(exclude_none=True)
    rust = rust_engine.enabled()
    # Keep new room bindings and inherited targets in sync. The stored quality
    # caps the video even when the recorder is temporarily unreachable.
    lock = rust_engine.config_lock if 'quality' in changes else nullcontext()
    with _save_lock, lock, db() as c:
        previous = settings()
        if changes.get('transcribe') is False:
            changes['ai'] = False
        if changes.get('ai') and not changes.get('transcribe', previous['transcribe']):
            raise HTTPException(409, '请先开启自动生成字幕和文稿')
        if not rust and {'quality','danmaku'} & changes.keys():
            configure(previous|changes)
        if previous['keep_original'] and changes.get('keep_original') is False:
            c.execute("INSERT OR REPLACE INTO settings VALUES('cleanup_since',?)", (encode(time.time()),))
        if 'quality' in changes:
            c.execute("UPDATE douyin_rooms SET quality=? WHERE inherit_quality=1", (changes['quality'],))
            c.execute("""UPDATE rust_rooms SET quality=?,quality_pending=1
                         WHERE inherit_quality=1 AND removed=0 AND quality<>?""",
                      (changes['quality'], changes['quality']))
        c.executemany('INSERT OR REPLACE INTO settings VALUES(?,?)',[(k,encode(v)) for k,v in changes.items()])
    if rust and 'quality' in changes:
        for row in rust_engine.bindings():
            if row['quality_pending'] and row['mode'] != 'staged':
                try:
                    rust_engine.sync_quality(row)
                except HTTPException:
                    # The background reconciler retries pending changes.
                    break
    return preferences()

def cpu():
    with open('/proc/stat') as f:
        v = list(map(int,f.readline().split()[1:9]))
    return sum(v), v[3]+v[4]

def usage():
    if sys.platform == 'win32':
        import psutil
        return round(psutil.cpu_percent(interval=0.1)), round(psutil.virtual_memory().percent)
    start, idle = cpu()
    time.sleep(0.1)
    end, idle2 = cpu()
    with open('/proc/meminfo') as f:
        mem = {line.split(':')[0]:int(line.split()[1]) for line in f}
    return (round(100*(1-(idle2-idle)/max(1,end-start))),
            round(100-100*mem['MemAvailable']/mem['MemTotal']))

@api.get('/status')
def status():
    disk = shutil.disk_usage(ARCHIVE)
    cpu_percent, memory_percent = usage()
    error = ''
    version = ''
    try:
        if rust_engine.enabled():
            version = rust_engine.get('/health')['version']
        else:
            version = gql('{version{fullSemVer} rooms{streaming}}')['version']['fullSemVer']
    except HTTPException as e:
        error = e.detail
    return dict(engine='rust-srec' if rust_engine.enabled() else 'legacy',engine_version=version,
        recorder=not error,recorder_version=version,recorder_error=error,free_gb=round(disk.free/2**30,1),
        total_gb=round(disk.total/2**30,1),memory_percent=memory_percent,
        cpu_percent=cpu_percent,
        whisper=executable(BIN, 'whisper-cli').is_file() and (MODELS/'ggml-base.bin').is_file(),
        model=executable(BIN, 'llama-cli').is_file() and (MODELS/'qwen.gguf').is_file())

def initialize():
    """Apply global defaults without subscribing to, removing or logging any room."""
    from .common import init
    init()
    configure(settings())


if __name__ == '__main__':
    initialize()
