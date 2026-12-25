"""GraphQL adapter for the local official recording engine."""
import re
import shutil
import time
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .common import ARCHIVE, BIN, MODELS, db, encode, settings

api = APIRouter(prefix="/api")
URL = 'http://127.0.0.1:2356/graphql'
Quality = Literal['80','150','250','400','10000']

class Body(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

class Defaults(Body):
    quality: Quality | None = None
    danmaku: bool | None = None

class Preferences(Defaults):
    silence_db: float | None = Field(None,ge=-80,le=-10)
    silence_seconds: float | None = Field(None,ge=1,le=120)
    padding: float | None = Field(None,ge=0,le=10)
    speed: float | None = Field(None,ge=0.25,le=4)
    ai: bool | None = None
    paused: bool | None = None

class EditRoom(Defaults):
    auto: bool | None = None

class AddRoom(Body):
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
    order = dict.fromkeys([q,'150','250','400','80','10000'])
    return ','.join(codec+n for n in order for codec in ('avc','hevc'))

def options(data):
    result = {}
    if 'auto' in data:
        result['autoRecord'] = data['auto']
    if 'quality' in data:
        result['optionalRecordingQuality'] = option(quality(data['quality']))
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

@api.get('/rooms')
def rooms():
    result = gql("""{rooms{name title recording streaming danmakuConnected roomConfig{
        roomId autoRecord optionalRecordingQuality{hasValue value} optionalRecordDanmaku{hasValue value}
    }}}""")
    defaults = settings()
    items = []
    for room in result['rooms']:
        config = room['roomConfig']
        q, d = config['optionalRecordingQuality'], config['optionalRecordDanmaku']
        items.append(dict(room_id=config['roomId'], auto=config['autoRecord'],
            quality=re.sub('[^0-9]','',q['value'].split(',')[0]) if q['hasValue'] else defaults['quality'],
            danmaku=d['value'] if d['hasValue'] else defaults['danmaku'],
            name=room['name'] or str(config['roomId']),title=room['title'] or '',
            live=room['streaming'],recording=room['recording'],avatar='',
            connected=room['danmakuConnected']))
    return items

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
    match = re.fullmatch(r'(?:(?:https?://)?live\.bilibili\.com/(?:blanc/)?)?([1-9]\d{0,9})/?(?:[?#].*)?',data.room.strip())
    if not match:
        raise HTTPException(422,'请输入 B 站直播间号或直播间链接')
    rid = int(match[1])
    try:
        with httpx.Client(timeout=8,trust_env=False) as client:
            result = client.get('https://api.live.bilibili.com/room/v1/Room/room_init',params={'id':rid}).json()
    except (ValueError,httpx.HTTPError) as e:
        raise HTTPException(502,'暂时无法核对 B 站房间号') from e
    if result.get('code')!=0 or not result.get('data',{}).get('room_id'):
        raise HTTPException(422,'B 站未返回有效的直播间，请检查地址或稍后再试')
    rid=int(result['data']['room_id'])
    if any(r['room_id']==rid for r in rooms()):
        raise HTTPException(409,'已经在监控列表中')
    return action('addRoom',rid)

@api.patch('/rooms/{rid}')
def edit(rid:int,data:EditRoom):
    changed = options(data.model_dump(exclude_none=True))
    if changed:
        gql('mutation($id:Int!,$cfg:SetRoomConfigType!){setRoomConfig(roomId:$id,config:$cfg){roomConfig{roomId}}}',id=rid,cfg=changed)
    return {'ok':True}

@api.delete('/rooms/{rid}')
def remove(rid:int):
    if any(r['room_id']==rid and r['recording'] for r in rooms()):
        raise HTTPException(409,'请先停止当前录制')
    return action('removeRoom',rid)

@api.post('/rooms/{rid}/{command}')
def control(rid:int,command:Literal['start','stop']):
    if command=='start' and not any(r['room_id']==rid and r['live'] for r in rooms()):
        raise HTTPException(409,'直播间尚未开播')
    return action(command+'Recording',rid)

@api.get('/settings')
def preferences():
    return settings()|dict(archive=str(ARCHIVE),model='Qwen2.5 1.5B Q4_K_M',whisper='Whisper Base 多语言')

@api.patch('/settings')
def save(data:Preferences):
    changes = data.model_dump(exclude_none=True)
    if {'quality','danmaku'} & changes.keys():
        configure(settings()|changes)
    with db() as c:
        c.executemany('INSERT OR REPLACE INTO settings VALUES(?,?)',[(k,encode(v)) for k,v in changes.items()])
    return preferences()

def cpu():
    with open('/proc/stat') as f:
        v = list(map(int,f.readline().split()[1:9]))
    return sum(v), v[3]+v[4]

@api.get('/status')
def status():
    disk = shutil.disk_usage(ARCHIVE)
    with open('/proc/meminfo') as f:
        mem = {line.split(':')[0]:int(line.split()[1]) for line in f}
    error = ''
    start,idle = cpu()
    try:
        gql('{rooms{streaming}}')
    except HTTPException as e:
        error = e.detail
    time.sleep(0.1)
    end,idle2 = cpu()
    return dict(recorder=not error,recorder_error=error,free_gb=round(disk.free/2**30,1),
        total_gb=round(disk.total/2**30,1),memory_percent=round(100-100*mem['MemAvailable']/mem['MemTotal']),
        cpu_percent=round(100*(1-(idle2-idle)/max(1,end-start))),
        whisper=(BIN/'whisper-cli').is_file() and (MODELS/'ggml-base.bin').is_file(),
        model=(BIN/'llama-cli').is_file() and (MODELS/'qwen.gguf').is_file())

if __name__ == '__main__':
    from .common import init
    init()
    configure(settings())
    print(rooms())
