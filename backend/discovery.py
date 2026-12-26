"""Read-only lookups on fixed platform hosts. Search never creates a subscription."""
import html
import re
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import douyin, room_input

api = APIRouter()


class Search(BaseModel):
    platform: Literal['bilibili', 'douyin']
    query: str = Field(min_length=1, max_length=512)


def bilibili(query):
    home = 'https://www.bilibili.com/'
    with httpx.Client(timeout=6, trust_env=False, headers={'User-Agent': douyin.UA, 'Referer': home}) as client:
        if room_input._ROOM.fullmatch(query) or room_input._PROFILE.fullmatch(query):
            rid = room_input.resolve(query)
            base = 'https://api.live.bilibili.com/'
            room = client.get(base + 'room/v1/Room/get_info', params={'room_id': rid}).raise_for_status().json()['data']
            if not room:
                raise HTTPException(422, '未找到直播间，请检查房间号')
            anchor = client.get(base + 'live_user/v1/UserInfo/get_anchor_in_room',
                                params={'roomid': room['room_id']}).raise_for_status().json()['data']
            return [dict(room_id=str(room['room_id']), name=anchor['info']['uname'],
                         title=room['title'], live=room['live_status'] == 1)]
        client.get(home)
        response = client.get('https://api.bilibili.com/x/web-interface/search/type',
                              params={'search_type': 'live_user', 'keyword': query})
        data = response.raise_for_status().json()['data']
        return [dict(room_id=str(r['roomid']), name=html.unescape(re.sub('<[^>]+>', '', r['uname'])),
                     title=r.get('cate_name', ''), live=bool(r['is_live']))
                for r in (data.get('result') or [])[:10] if 0 < int(r['roomid']) < 2**31]


def search_douyin(query):
    if douyin.ROOM.fullmatch(query):
        web_id = douyin.parse(query)
        info = douyin.lookup(web_id)
        return [dict(room_id=web_id, name=info.name, title=info.title, live=info.live)]
    if '://' in query:
        raise HTTPException(422, '请复制网页版直播间链接，或输入抖音号')
    with httpx.Client(timeout=6, trust_env=False, headers={'User-Agent': douyin.UA,
                                                         'Referer': 'https://www.douyin.com/'}) as client:
        response = client.get('https://www.douyin.com/aweme/v1/web/live/search/',
                              params=dict(aid=6383, search_channel='aweme_live', keyword=query,
                                          offset=0, count=10))
        data = response.raise_for_status().json()
        if data.get('status_code') != 0:
            raise HTTPException(502, '抖音暂不允许匿名搜索昵称。请在抖音找到账号后，输入抖音号查询。')
        results = []
        for item in data['data'][:10]:
            room = item.get('lives') or item.get('room') or {}
            owner = room.get('owner') or {}
            web_id = owner.get('web_rid') or room.get('web_rid') or owner.get('display_id')
            if web_id and owner.get('nickname'):
                results.append(dict(room_id=douyin.parse(str(web_id)), name=owner['nickname'],
                                    title=room.get('title', ''), live=room.get('status') == 2))
        return results


@api.post('/api/room-search')
def search(data: Search):
    query = data.query.strip()
    if not query:
        raise HTTPException(422, '请输入搜索内容')
    try:
        return search_douyin(query) if data.platform == 'douyin' else bilibili(query)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(502, '平台查询暂不可用，请稍后重试或直接添加直播间链接') from exc
