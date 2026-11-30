"""ABC 실시간 슛 분석 서버 (aiohttp, :8765).
  GET  /live/health   상태
  WS   /live/ws       카메라 프레임 업로드 + 이벤트 수신
프로토콜: 텍스트 JSON {type:start|pause|resume|end} / 바이너리 = 8바이트 float64(LE, 세션 기준 촬영 시각 s) + JPEG.
"""
import asyncio, json, os, random, string, struct, sys, time, threading
from datetime import datetime
from aiohttp import web, WSMsgType

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
RUNS = os.path.join(os.path.dirname(HERE), "runs")
STATE = {"active": None}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


async def health(request):
    a = STATE["active"]
    return web.json_response({"ok": True, "busy": a is not None, "sid": a.sid if a else None})


async def ws_handler(request):
    from engine import LiveSession, FPS
    ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024, heartbeat=20)
    await ws.prepare(request)
    loop = asyncio.get_running_loop()
    sess = None
    ended = False

    def emit(m):
        if ws.closed:
            return
        asyncio.run_coroutine_threadsafe(ws.send_str(json.dumps(m, ensure_ascii=False, default=str)), loop)

    async def finish():
        nonlocal sess
        s = sess
        if s is None:
            return None
        sess = None
        stats = await loop.run_in_executor(None, s.finish)
        if STATE["active"] is s:
            STATE["active"] = None
        log("session saved", s.sid, "shots", len(stats["shots"]))
        return stats

    try:
        async for msg in ws:
            if msg.type == WSMsgType.BINARY:
                if sess is not None and len(msg.data) > 8:
                    t = struct.unpack("<d", msg.data[:8])[0]
                    sess.push(t, msg.data[8:])
            elif msg.type == WSMsgType.TEXT:
                m = json.loads(msg.data)
                ty = m.get("type")
                if ty == "start" and sess is None:
                    if STATE["active"] is not None:
                        await ws.send_json({"type": "error", "message": "다른 기기에서 실시간 훈련 중이에요. 잠시 후 다시 시도해 주세요."})
                        continue
                    sid = "live_" + datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=4))
                    out = os.path.join(RUNS, sid)
                    h = m.get("heightCm"); d = m.get("distanceM")
                    fps = float(m.get("fps") or FPS)
                    sess = await loop.run_in_executor(None, lambda: LiveSession(sid, out, emit, height_cm=float(h) if h else None,
                                                                                distance_m=float(d) if d else None, fps=fps, log=log))
                    STATE["active"] = sess
                    json.dump({"sid": sid, "params": m, "started": datetime.now().isoformat()}, open(os.path.join(out, "live_params.json"), "w"), ensure_ascii=False)
                    log("session start", sid, m)
                    await ws.send_json({"type": "session", "sid": sid, "fps": fps})
                    s = sess
                    await loop.run_in_executor(None, lambda: s.coach_ready.wait(60))
                    await ws.send_json({"type": "ready", "sid": sid})
                elif ty == "end":
                    ended = True
                    sid = sess.sid if sess else None
                    await ws.send_json({"type": "finishing", "sid": sid})
                    stats = await finish()
                    if stats is not None:
                        await ws.send_json({"type": "final", "sid": sid, "shots": len([s for s in stats["shots"] if s.get("status") == "done"]),
                                            "detected": len(stats["shots"]), "ignored": len(stats["ignored"])})
                    await ws.close()
                    break
                elif ty == "ping":
                    await ws.send_json({"type": "pong", "t": m.get("t")})
            elif msg.type == WSMsgType.ERROR:
                break
    finally:
        if sess is not None and not ended:
            log("ws closed without end → saving session")
            await finish()
    return ws


def main():
    from engine import extract_models
    log("loading models...")
    extract_models()
    app = web.Application(client_max_size=16 * 1024 * 1024)
    app.router.add_get("/live/health", health)
    app.router.add_get("/live/ws", ws_handler)
    port = int(os.environ.get("ABC_LIVE_PORT", "8765"))
    log(f"ABC live server on :{port}")
    web.run_app(app, host="127.0.0.1", port=port, print=None)


if __name__ == "__main__":
    main()
