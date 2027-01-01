"""One same-origin LAN endpoint for playback and recorder administration."""
import asyncio
import ipaddress
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import common, recorder, library, queue, douyin, capture, discovery, rust_engine

@asynccontextmanager
async def lifespan(app):
    common.init()
    if not rust_engine.enabled():
        async with capture.monitor():
            yield
        return

    async def supervise():
        while True:
            try:
                await asyncio.to_thread(rust_engine.reconcile)
            except Exception:
                logging.getLogger(__name__).exception('本场录制状态同步失败')
            await asyncio.sleep(15)

    task = asyncio.create_task(supervise())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

app = FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
networks = [ipaddress.ip_network(n) for n in
            os.getenv('BILI_NETWORKS','127.0.0.0/8,192.168.1.0/24,192.168.31.0/24').split(',')]

@app.middleware("http")
async def lan(request: Request, call_next):
    host = request.headers.get('host','').partition(':')[0]
    try:
        allowed = all(any(ipaddress.ip_address(addr) in n for n in networks)
                      for addr in (request.client.host,request.scope['server'][0]))
        valid_host = host in {'localhost','live-study.local'} or any(ipaddress.ip_address(host) in n for n in networks)
    except ValueError:
        allowed=valid_host=False
    origin = request.headers.get('origin','')
    if (not allowed or not valid_host or
        (origin and origin != 'http://'+request.headers.get('host')) or
        request.headers.get('sec-fetch-site')=='cross-site' and request.method not in ('GET','HEAD')):
        return JSONResponse({'detail':'仅允许局域网同站访问'},403)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='SAMEORIGIN'
    response.headers['Referrer-Policy']='same-origin'
    if request.url.path.startswith('/api/') or response.headers.get('content-type','').startswith('text/html'):
        response.headers['Cache-Control']='no-store'
    return response

for router in (library.api,discovery.api,douyin.api,recorder.api,queue.api):
    app.include_router(router)
app.mount('/',StaticFiles(directory=common.ROOT/'releases/current',html=True),name='frontend')
