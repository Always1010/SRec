"""Parse Bilibili IDs locally. Never fetch URLs supplied by the browser."""
import re

import httpx
from fastapi import HTTPException

_ROOM = re.compile(r'(?:(?:https?://)?live\.bilibili\.com/(?:blanc/)?)?([1-9][0-9]{0,9})/?(?:[?#].*)?', re.I)
_PROFILE = re.compile(
    r'(?:(?:https?://)?(?:space\.bilibili\.com/|m\.bilibili\.com/space/)|uid\s*[:：]?\s*)'
    r'([1-9][0-9]{0,18})(?:/[^?#]*)?(?:[?#].*)?', re.I)
_MAX_ROOM = 2**31 - 1  # GraphQL Int in the current recorder.


def _room_for_user(uid: str) -> int:
    try:
        with httpx.Client(timeout=6, trust_env=False, follow_redirects=False,
                          headers={'Accept': 'application/json', 'User-Agent': 'LiveStudy/1.0'}) as client:
            response = client.get('https://api.live.bilibili.com/room/v1/Room/getRoomInfoOld',
                                  params={'mid': uid})
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict) or payload.get('code') != 0:
            raise ValueError('invalid API response')
        data = payload.get('data')
        if not isinstance(data, dict):
            raise ValueError('invalid room data')
        if data.get('roomStatus') == 0 or data.get('roomid') in (0, '0'):
            raise HTTPException(422, '该 UP 主暂未开通直播间，请核对 UID 或使用直播间链接')
        return int(data['roomid'])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(502, '暂时无法查询 UP 主，请直接粘贴直播间链接或稍后重试') from exc


def resolve(value: str) -> int:
    value = value.strip()
    room = _ROOM.fullmatch(value)
    profile = _PROFILE.fullmatch(value)
    if room:
        rid = int(room[1])
    elif profile and int(profile[1]) < 2**63:
        rid = _room_for_user(profile[1])
    else:
        raise HTTPException(422, '请输入 B 站直播间号、直播间链接、个人空间链接或 UID:数字')
    if not 0 < rid <= _MAX_ROOM:
        raise HTTPException(422, '录播引擎不支持这个房间号。若输入的是用户编号，请在前面加 UID:')
    return rid
