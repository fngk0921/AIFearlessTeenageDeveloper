"""오프라인 실시간 시뮬레이터: 영상 파일을 실제 속도(15fps)로 LiveSession 에 밀어 넣고 이벤트/지연을 기록."""
import argparse, json, os, sys, time
import cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    from engine import LiveSession, extract_models
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--start", type=float, default=0); ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--out", required=True); ap.add_argument("--height", type=float, default=None); ap.add_argument("--dist", type=float, default=None)
    ap.add_argument("--fps", type=float, default=15); ap.add_argument("--long", type=int, default=640)
    a = ap.parse_args()
    extract_models()
    events = []
    T = {"0": time.time()}

    def emit(m):
        if m["type"] == "overlay":
            return
        m = dict(m); m["wall"] = time.time() - T["0"]
        events.append(m)
        print(f"{m['wall']:7.2f}s", json.dumps({k: v for k, v in m.items() if k not in ('wall', 'timing_ms', 'correction', 'good')}, ensure_ascii=False)[:200], flush=True)
    S = LiveSession("sim", a.out, emit, height_cm=a.height, distance_m=a.dist, fps=a.fps)
    S.coach_ready.wait(60)
    cap = cv2.VideoCapture(a.video); cap.set(cv2.CAP_PROP_POS_MSEC, a.start * 1000)
    T["0"] = time.time()
    next_t = 0.0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        vt = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 - a.start
        if a.end is not None and vt > a.end - a.start:
            break
        if vt + 1e-6 < next_t:
            continue
        next_t += 1 / a.fps
        h, w = fr.shape[:2]; sc = a.long / max(h, w)
        fr = cv2.resize(fr, (int(w * sc) // 2 * 2, int(h * sc) // 2 * 2), interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode(".jpg", fr, [cv2.IMWRITE_JPEG_QUALITY, 75])
        d = T["0"] + vt - time.time()
        if d > 0:
            time.sleep(d)
        S.push(vt, jpg.tobytes())
    print("input done", round(time.time() - T["0"], 1), flush=True)
    stats = S.finish()
    for m in events:
        if m["type"] == "feedback":
            m["latency_from_release_s"] = round(m["wall"] - m["t_release"], 2)
    json.dump({"events": events, "stats": stats}, open(os.path.join(a.out, "sim_events.json"), "w"), ensure_ascii=False, indent=1, default=str)
    fb = {m["n"]: m for m in events if m["type"] == "feedback"}
    print("SHOTS", [(round(s["t_release"], 2), s["outcome"]) for s in stats["shots"]])
    print("LAT", [(n, fb[n].get("latency_from_release_s"), (fb[n].get("timing_ms") or {}).get("total_job")) for n in sorted(fb)])
    print("IGN", stats["ignored"]); print("proc ms", stats["proc_ms_mean"], stats["proc_ms_p95"], "dropped", stats["dropped"], "frames", stats["frames"])


if __name__ == "__main__":
    main()
