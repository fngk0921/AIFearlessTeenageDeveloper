"""ABC 실시간(라이브) 슛 분석 엔진.

카메라 프레임(JPEG + 촬영 시각)을 받아
 1) 추출 스레드: 모든 프레임에 가벼운 추론(YOLO26m-pose imgsz384 + 공/골대 YOLO imgsz640 + 카메라 흔들림) → 프레임 기록
 2) 감지 스레드: 1초마다 최근 8초 구간에 기존 Analyzer(슛 상태머신: 소유→딥→셋→릴리즈→비행→결과)를 돌려
    '릴리즈 후 2.2초 이상 지난' 슛만 확정 (패스/리바운드/펌프페이크는 Analyzer가 거부)
 3) 코칭 스레드(FIFO 큐): 확정된 슛마다 슈터 주변 크롭 포즈 재추론 → Analyzer 재실행 → RTMW 전신 → Coach
    → 슛 피드백 이벤트. 주석 영상 렌더는 하지 않음(요청 시 render_live.py).
겹치는 슛(피드백 전에 다음 슛)은 큐에 차례로 쌓여 각각 처리된다.
"""
import bisect, copy, json, os, pickle, queue, sys, threading, time, traceback
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
WEIGHTS = os.path.join(ROOT, "weights")

from sf.extract import ball_color, _flow_motion  # noqa: E402
from sf.core import Analyzer, angle3  # noqa: E402

FPS = 20.0
WINDOW_S = 8.0
CONFIRM_AFTER_S = 2.0      # 릴리즈 후 이만큼 데이터가 쌓이면 확정(결과 판정에 필요)
GAP_S = 0.6                # 이보다 긴 프레임 공백(일시정지 등)은 구간을 끊음
POSE_IMGSZ, BALL_IMGSZ, REFINE_IMGSZ = 480, 640, 384
OV = os.path.join(WEIGHTS, "ov")


def load_yolo(kind):
    """OpenVINO 변환 모델(약 3배 빠름)이 있으면 사용, 없으면 PyTorch."""
    from ultralytics import YOLO
    ov = os.path.join(OV, "pose_dyn_openvino_model" if kind == "pose" else "ball_dyn_openvino_model")
    if os.path.isdir(ov) and os.environ.get("ABC_NO_OV") != "1":
        return YOLO(ov, task="pose" if kind == "pose" else "detect")
    return YOLO(os.path.join(WEIGHTS, "yolo26m-pose.pt" if kind == "pose" else "best_avishah.pt"))


_models = {}
_mlock = threading.Lock()


def extract_models(threads=None):
    """추출(메인 프로세스)용 모델."""
    with _mlock:
        if not _models:
            import torch
            torch.set_num_threads(int(threads or os.environ.get("ABC_TORCH_THREADS", "5")))
            _models["pose"] = load_yolo("pose")
            _models["ball"] = load_yolo("ball")
            z = np.zeros((360, 640, 3), np.uint8)
            _models["pose"].predict(z, imgsz=POSE_IMGSZ, verbose=False)
            _models["ball"].predict(z, imgsz=BALL_IMGSZ, verbose=False)
        return _models


def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, np.floating):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, float):
        return None if not np.isfinite(o) else o
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.ndarray):
        return jsonable(o.tolist())
    return o


SKEL = [(5, 7), (7, 9), (6, 8), (8, 10), (5, 6), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16)]


def resample(recs, fps):
    """프레임 기록 → 균일 fps 격자 data dict (마지막 공백 이후만)."""
    for j in range(len(recs) - 1, 0, -1):
        if recs[j]["gap"]:
            recs = recs[j:]
            break
    if len(recs) < 10:
        return None
    ta, tb = recs[0]["t"], recs[-1]["t"]
    ts = [r["t"] for r in recs]
    frames, last_src = [], None
    for k in range(int((tb - ta) * fps) + 1):
        g = ta + k / fps
        j = bisect.bisect_left(ts, g)
        if j > 0 and (j == len(ts) or abs(ts[j - 1] - g) <= abs(ts[j] - g)):
            j -= 1
        r = recs[j]
        dup = last_src == r["i"]
        fr = dict(r)
        fr["i"] = k; fr["t"] = g; fr["src"] = r["i"]
        if dup or k == 0:
            fr["M"] = None
        fr["cut"] = bool(r["cut"]) and not dup and k > 0
        frames.append(fr)
        last_src = r["i"]
    return {"video": None, "fps": fps, "W": recs[0]["W"], "H": recs[0]["H"], "start": ta, "frames": frames}


# ====================================================================== 2) detector process
def _pin(cores):
    try:
        n = os.cpu_count() or 8
        cs = {c for c in cores if c < n}
        if n >= 6 and cs:
            os.sched_setaffinity(0, cs)
    except Exception:
        pass


def detector_proc(det_q, job_q, ev_q, cfg):
    import queue as Q
    _pin(cfg.get("det_cores", []))
    recs, rec_t = [], []
    shots, ignored = [], []
    last_checked = -1e9
    fps = cfg["fps"]
    noop = lambda *a, **k: None

    def detect(final=False):
        if len(recs) < 10:
            return
        tb = rec_t[-1]
        j0 = bisect.bisect_left(rec_t, tb - WINDOW_S)
        data = resample(recs[j0:], fps)
        if data is None:
            return
        t0 = time.time()
        A = Analyzer(data, shooter_height_cm=cfg.get("height_cm"), shot_distance_m=cfg.get("distance_m"), log=noop)
        results = A.run()
        an_ms = round((time.time() - t0) * 1000)
        ta = data["start"]
        for i, r in enumerate(results):
            rel = (r.get("times_s") or {}).get("release")
            if rel is None:
                continue
            if rel > tb - (0.0 if final else CONFIRM_AFTER_S) or rel < ta + 1.2:
                continue
            if any(abs(s["t_release"] - rel) < 0.6 for s in shots):
                continue
            n = len(shots) + 1
            src = data["frames"][r["frames"]["release"]]["src"]
            shot = {"n": n, "t_release": rel, "detected_wall": time.time(), "release_src": src, "t_window_end": tb,
                    "outcome": (r.get("outcome") or {}).get("result", "unknown"), "analyze_ms": an_ms, "error": r.get("error")}
            shots.append(shot)
            ev_q.put({"type": "shot", "n": n, "t_release": round(rel, 3), "outcome": shot["outcome"], "_shot": shot})
            job_q.put((shot, data, i))
        for rj in A.rejected:
            t = rj.get("t")
            if t is None or (not final and t > tb - CONFIRM_AFTER_S):
                continue
            if any(abs(x["t"] - t) < 0.6 for x in ignored) or any(abs(s["t_release"] - t) < 0.6 for s in shots):
                continue
            ignored.append({"t": round(t, 2), "reason": rj.get("reason")})
            ev_q.put({"type": "ignored", "t": round(t, 2), "reason": rj.get("reason")})

    while True:
        end = False
        try:
            item = det_q.get(timeout=0.25)
            while True:
                if item == "END":
                    end = True
                    break
                recs.append(item); rec_t.append(item["t"])
                item = det_q.get_nowait()
        except Q.Empty:
            pass
        try:
            if end:
                detect(final=True)
                job_q.put("END")
                ev_q.put({"type": "_detector_done", "ignored": ignored})
                return
            if rec_t and rec_t[-1] - last_checked >= 0.5:
                last_checked = rec_t[-1]
                detect()
        except Exception:
            ev_q.put({"type": "_log", "msg": "detect error\n" + traceback.format_exc()})


# ====================================================================== 3) coach process
def coach_proc(job_q, ev_q, cfg):
    _pin(cfg.get("coach_cores", []))
    import torch
    th = int(cfg.get("coach_threads", 3))
    torch.set_num_threads(th)
    import onnxruntime as ort
    from rtmlib import RTMPose
    from sf.wholebody import RTMW_URL
    from sf.coach import Coach
    refine = load_yolo("pose")
    refine.predict(np.zeros((384, 288, 3), np.uint8), imgsz=REFINE_IMGSZ, verbose=False)
    rtmw = RTMPose(RTMW_URL, model_input_size=(288, 384), backend="onnxruntime", device="cpu")
    so = ort.SessionOptions(); so.intra_op_num_threads = th; so.inter_op_num_threads = 1
    path = os.path.join(os.path.expanduser("~/.cache/rtmlib/hub/checkpoints"), os.path.basename(RTMW_URL).replace(".zip", ".onnx"))
    if os.path.exists(path):
        rtmw.session = ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])
    ev_q.put({"type": "_coach_ready"})
    out, fps = cfg["out"], cfg["fps"]
    noop = lambda *a, **k: None

    def img(src):
        return cv2.imread(os.path.join(out, "frames", f"{src:06d}.jpg"))

    def refine_data(data, A, i):
        sh, r = A.shots[i], A.results[i]
        P = sh["P"]
        tid = [k for k, v in A.pid.items() if v == P][0]
        f = r["frames"]
        k0 = max(0, f["dip_start"] - int(0.3 * fps)); k1 = min(A.F, f["release"] + int(0.8 * fps))
        data2 = dict(data); frames = list(data["frames"]); cache = {}
        for k in range(k0, k1):
            fr = frames[k]
            ps = [p for p in fr["persons"] if p["id"] == tid]
            if not ps:
                continue
            p = ps[0]; src = fr["src"]
            if src not in cache:
                im = img(src); newp = None
                if im is not None:
                    x1, y1, x2, y2 = p["box"]; w, h = x2 - x1, y2 - y1; cx = (x1 + x2) / 2
                    X1, X2 = int(max(0, cx - 0.9 * w - 0.15 * h)), int(min(im.shape[1], cx + 0.9 * w + 0.15 * h))
                    Y1, Y2 = int(max(0, y1 - 0.35 * h)), int(min(im.shape[0], y2 + 0.08 * h))
                    crop = im[Y1:Y2, X1:X2]
                    if crop.size:
                        rr = refine.predict(crop, imgsz=REFINE_IMGSZ, conf=0.2, verbose=False)[0]
                        if rr.boxes is not None and len(rr.boxes):
                            bx = rr.boxes.xyxy.cpu().numpy() + np.array([X1, Y1, X1, Y1])
                            ious = []
                            for bb in bx:
                                ix = max(0, min(bb[2], x2) - max(bb[0], x1)); iy = max(0, min(bb[3], y2) - max(bb[1], y1))
                                inter = ix * iy
                                ious.append(inter / ((bb[2] - bb[0]) * (bb[3] - bb[1]) + w * h - inter + 1e-6))
                            j = int(np.argmax(ious))
                            if ious[j] > 0.4:
                                kxy = rr.keypoints.xy.cpu().numpy()[j] + np.array([X1, Y1])
                                kc = rr.keypoints.conf.cpu().numpy()[j]
                                newp = {"id": tid, "box": bx[j].astype(np.float32), "conf": p["conf"],
                                        "kp": np.concatenate([kxy, kc[:, None]], 1).astype(np.float32)}
                cache[src] = newp
            if cache[src] is not None:
                fr2 = dict(fr); fr2["persons"] = [cache[src] if q["id"] == tid else q for q in fr["persons"]]
                frames[k] = fr2
        data2["frames"] = frames
        return data2

    def series(A, i, r):
        P = A.shots[i]["P"]
        right = r.get("shooting_hand", "right") == "right"
        SH, EL, WR, HI, KN, AN = (6, 8, 10, 12, 14, 16) if right else (5, 7, 9, 11, 13, 15)
        rel = r["times_s"]["release"]
        t0 = r["times_s"].get("dip_start", rel) - 0.6; t1 = rel + 1.2
        ks = [k for k in range(A.F) if t0 <= A.t[k] <= t1]
        kp = A.kp[P][ks]; conf = kp[:, :, 2]
        elb = angle3(kp[:, SH, :2], kp[:, EL, :2], kp[:, WR, :2]); knee = angle3(kp[:, HI, :2], kp[:, KN, :2], kp[:, AN, :2])
        f = lambda v: [None if not np.isfinite(x) else round(float(x), 1) for x in v]
        return {"t": [round(float(A.t[k]), 3) for k in ks], "elbow_deg": f(elb), "elbow_conf": f(np.nanmin(conf[:, [SH, EL, WR]], axis=1) * 100),
                "knee_deg": f(knee), "knee_conf": f(np.nanmin(conf[:, [HI, KN, AN]], axis=1) * 100), "match_dt": 0.0}

    def keyframes(A, i, r, n):
        P = A.shots[i]["P"]; f = r["frames"]; outl = []
        ks = [(f.get("dip_start"), "1_딥시작"), (f.get("set"), "4_셋포인트"), (f.get("release"), "5_릴리즈"),
              (min(A.F - 1, f["release"] + int(0.3 * fps)), "6_팔로스루")]
        for k, name in ks:
            if k is None:
                continue
            im = img(A.frames[k]["src"])
            if im is None:
                continue
            kp = A.kp[P, k]
            for a, b in SKEL:
                if kp[a, 2] > 0.3 and kp[b, 2] > 0.3:
                    cv2.line(im, tuple(int(v) for v in kp[a, :2]), tuple(int(v) for v in kp[b, :2]), (56, 106, 239), 2, cv2.LINE_AA)
            for j in range(5, 17):
                if kp[j, 2] > 0.3:
                    cv2.circle(im, tuple(int(v) for v in kp[j, :2]), 3, (242, 250, 255), -1, cv2.LINE_AA)
            fn = f"shot{n}_{name}.jpg"
            cv2.imwrite(os.path.join(out, "keyframes", fn), im, [cv2.IMWRITE_JPEG_QUALITY, 88])
            outl.append(fn)
        return outl

    while True:
        job = job_q.get()
        if job == "END":
            ev_q.put({"type": "_coach_done"})
            return
        shot, data, i = job
        t0 = time.time()
        try:
            A = Analyzer(data, shooter_height_cm=cfg.get("height_cm"), shot_distance_m=cfg.get("distance_m"), log=noop)
            A.run()
            rel = shot["t_release"]
            data2 = refine_data(data, A, i)
            t_ref = time.time()
            A2 = Analyzer(data2, shooter_height_cm=cfg.get("height_cm"), shot_distance_m=cfg.get("distance_m"), log=noop)
            res2 = A2.run()
            cand = [(abs(r["times_s"]["release"] - rel), j) for j, r in enumerate(res2)
                    if "error" not in r and (r.get("times_s") or {}).get("release") is not None]
            A_use, i_use = (A2, min(cand)[1]) if cand and min(cand)[0] < 0.4 else (A, i)
            r = A_use.results[i_use]
            if "error" in r:
                raise RuntimeError(r["error"])
            P = A_use.shots[i_use]["P"]; f = r["frames"]
            wb, cache = {}, {}
            need = set(range(f["dip_bottom"] - 4, f["dip_bottom"] + 5)) | {f["set"]} | set(range(f["release"], f["release"] + int(0.45 * fps) + 1))
            for k in sorted(need):
                if k < 0 or k >= A_use.F or not np.isfinite(A_use.box[P, k, 0]):
                    continue
                src = A_use.frames[k]["src"]
                if src not in cache:
                    im = img(src)
                    if im is None:
                        continue
                    x1, y1, x2, y2 = A_use.box[P, k]; w, h = x2 - x1, y2 - y1
                    bb = [max(0, x1 - 0.1 * w), max(0, y1 - 0.08 * h), min(im.shape[1], x2 + 0.1 * w), min(im.shape[0], y2 + 0.05 * h)]
                    kp, sc = rtmw(im, bboxes=[bb])
                    cache[src] = np.concatenate([kp[0], sc[0][:, None]], 1).astype(np.float32)
                wb[k] = cache[src]
            t_wb = time.time()
            coach = Coach(A_use, i_use, wb).run()
            r = dict(r); r["coach"] = coach
            t_done = time.time()
            res = jsonable(r)
            ser = series(A_use, i_use, r)
            kfs = keyframes(A_use, i_use, r, shot["n"])
            timing = {"queue_wait": round((t0 - shot["detected_wall"]) * 1000), "refine": round((t_ref - t0) * 1000),
                      "reanalyze_rtmw": round((t_wb - t_ref) * 1000), "coach": round((t_done - t_wb) * 1000),
                      "total_job": round((time.time() - t0) * 1000)}
            corr = (coach.get("corrections") or [None])[0]
            m = r.get("metrics", {})

            def mv(k):
                x = m.get(k) or {}
                return x.get("value") if x.get("status") not in ("unavailable", "unreliable") else None
            good = [g for g in (coach.get("realtime") or []) if any(w in str(g.get("judgment") or "") for w in ("양호", "일치", "좋", "준비됨"))][:1]
            ev_q.put({"type": "feedback", "n": shot["n"], "t_release": round(rel, 3),
                      "outcome": (r.get("outcome") or {}).get("result", "unknown"), "correction": jsonable(corr), "good": jsonable(good),
                      "metrics": {"elbow_release_deg": mv("elbow_angle_release_deg"), "set_to_release_ms": mv("set_to_release_ms"),
                                  "knee_min_deg": mv("knee_angle_min_deg")},
                      "timing_ms": timing, "_result": res, "_series": ser, "_keyframes": kfs})
        except Exception as e:
            ev_q.put({"type": "_log", "msg": "coach error\n" + traceback.format_exc()})
            ev_q.put({"type": "feedback", "n": shot["n"], "t_release": round(shot["t_release"], 3), "outcome": shot["outcome"],
                      "error": str(e)[:200]})


# ====================================================================== 1) main-process session
class LiveSession:
    def __init__(self, sid, out_dir, emit, height_cm=None, distance_m=None, fps=FPS, log=print):
        import multiprocessing as mp
        self.sid, self.out, self.emit, self.log = sid, out_dir, emit, log
        self.height_cm, self.distance_m, self.fps = height_cm, distance_m, float(fps)
        os.makedirs(os.path.join(out_dir, "frames"), exist_ok=True)
        os.makedirs(os.path.join(out_dir, "keyframes"), exist_ok=True)
        self.inq = queue.Queue()
        self.n_recs = 0
        self.first_t = self.last_t = None
        self.W = self.H = None
        self.shots = {}
        self.ignored = []
        self.stop = threading.Event()
        self.dropped = 0
        self.proc_ms = []
        self.track_state, self.track_cand, self.track_cand_since = "ok", "ok", None
        self.arrival = {}
        self.recs = []
        self.m = extract_models()
        ctx = mp.get_context("spawn")
        self.det_q, self.job_q, self.ev_q = ctx.Queue(), ctx.Queue(), ctx.Queue()
        n = os.cpu_count() or 8
        cfg = {"fps": self.fps, "height_cm": height_cm, "distance_m": distance_m, "out": out_dir,
               "coach_threads": 3, "coach_cores": [n - 3, n - 2, n - 1], "det_cores": [n - 1]}
        _pin(range(0, n - 3))
        self.procs = [ctx.Process(target=detector_proc, args=(self.det_q, self.job_q, self.ev_q, cfg), daemon=True),
                      ctx.Process(target=coach_proc, args=(self.job_q, self.ev_q, cfg), daemon=True)]
        for p in self.procs:
            p.start()
        self.coach_ready = threading.Event()
        self.det_done = threading.Event()
        self.coach_done = threading.Event()
        self.th = [threading.Thread(target=self._extract_loop, daemon=True), threading.Thread(target=self._event_loop, daemon=True)]
        for t in self.th:
            t.start()

    def push(self, t, jpeg):
        self.inq.put((float(t), bytes(jpeg), time.time()))

    # ---------------------------------------------------- events from worker processes
    def _event_loop(self):
        import queue as Q
        while True:
            try:
                m = self.ev_q.get(timeout=0.5)
            except Q.Empty:
                if self.coach_done.is_set():
                    return
                continue
            except (EOFError, OSError):
                return
            ty = m.get("type")
            if ty == "_coach_ready":
                self.coach_ready.set(); continue
            if ty == "_log":
                self.log(m["msg"]); continue
            if ty == "_detector_done":
                self.det_done.set(); continue
            if ty == "_coach_done":
                self.coach_done.set(); continue
            if ty == "shot":
                s = m.pop("_shot")
                s["release_arrival_wall"] = self.arrival.get(s["release_src"])
                s["status"] = "queued"
                self.shots[s["n"]] = s
                m["pending"] = sum(1 for x in self.shots.values() if x["status"] != "done")
                self.log(f"[live] shot {s['n']} release={s['t_release']:.2f}s detected +{s['t_window_end'] - s['t_release']:.1f}s outcome={s['outcome']}")
            elif ty == "ignored":
                self.ignored.append({"t": m["t"], "reason": m["reason"]})
            elif ty == "feedback":
                s = self.shots.get(m["n"], {"n": m["n"], "t_release": m["t_release"]})
                s["status"] = "done"
                s["feedback_wall"] = time.time()
                if "_result" in m:
                    s["result"], s["series"], s["keyframes"] = m.pop("_result"), m.pop("_series"), m.pop("_keyframes")
                s["timing_ms"] = m.get("timing_ms")
                if s.get("release_arrival_wall"):
                    s["server_latency_s"] = round(s["feedback_wall"] - s["release_arrival_wall"], 2)
                m["server_latency_s"] = s.get("server_latency_s")
                m["pending"] = sum(1 for x in self.shots.values() if x["status"] != "done")
                self.log(f"[live] shot {m['n']} feedback latency {s.get('server_latency_s')}s timing {m.get('timing_ms')}")
            self.emit(m)

    # ---------------------------------------------------- extraction
    def _extract_loop(self):
        pose, ballm = self.m["pose"], self.m["ball"]
        prev_g = prev_hist = None
        last_t = None
        if getattr(pose, "predictor", None) is not None and hasattr(pose.predictor, "trackers"):
            del pose.predictor.trackers  # 세션마다 트래커 초기화
        while not self.stop.is_set():
            try:
                t, jpeg, arr = self.inq.get(timeout=0.2)
            except queue.Empty:
                continue
            if self.inq.qsize() > 2 * self.fps and (self.n_recs % 2 == 1):
                self.dropped += 1
                continue
            t0 = time.time()
            frame = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                continue
            H, W = frame.shape[:2]
            if self.W is None:
                self.W, self.H = W, H
            elif (W, H) != (self.W, self.H):
                frame = cv2.resize(frame, (self.W, self.H)); H, W = self.H, self.W
            idx = self.n_recs
            with open(os.path.join(self.out, "frames", f"{idx:06d}.jpg"), "wb") as f:
                f.write(jpeg)
            rec = {"i": idx, "t": t, "W": W, "H": H}
            r = pose.track(frame, persist=True, tracker="bytetrack.yaml", imgsz=POSE_IMGSZ, conf=0.25, verbose=False)[0]
            persons = []
            if r.boxes is not None and len(r.boxes):
                ids = r.boxes.id.cpu().numpy().astype(int) if r.boxes.id is not None else -np.arange(1, len(r.boxes) + 1) - 100000 * (idx + 1)
                boxes = r.boxes.xyxy.cpu().numpy(); confs = r.boxes.conf.cpu().numpy()
                kxy = r.keypoints.xy.cpu().numpy()
                kc = r.keypoints.conf.cpu().numpy() if r.keypoints.conf is not None else np.ones(kxy.shape[:2])
                for j in range(len(boxes)):
                    persons.append({"id": int(ids[j]), "box": boxes[j].astype(np.float32), "conf": float(confs[j]),
                                    "kp": np.concatenate([kxy[j], kc[j][:, None]], 1).astype(np.float32)})
            rec["persons"] = persons
            b = ballm(frame, imgsz=BALL_IMGSZ, conf=0.08, verbose=False)[0]
            balls, hoops = [], []
            for c, s, xy in zip(b.boxes.cls.cpu().numpy(), b.boxes.conf.cpu().numpy(), b.boxes.xyxy.cpu().numpy()):
                (balls if int(c) == 0 else hoops).append((float(s), xy.astype(np.float32)))
            rec["balls"], rec["hoops"] = balls, hoops
            rec["ball_color"] = [ball_color(frame, xy) for _, xy in balls]
            sc = 360.0 / max(W, H)
            small = cv2.resize(frame, (int(W * sc), int(H * sc)))
            g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [30, 32], [0, 180, 0, 256]); cv2.normalize(hist, hist)
            cut, M = False, None
            gap = last_t is not None and t - last_t > GAP_S
            if prev_g is not None and not gap:
                corr = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL)
                mask = np.full(g.shape, 255, np.uint8)
                for p in persons:
                    x1, y1, x2, y2 = (p["box"] * sc).astype(int)
                    mask[max(0, y1):y2, max(0, x1):x2] = 0
                Ms, inl = _flow_motion(prev_g, g, mask)
                if Ms is not None:
                    M = Ms.copy(); M[:, 2] /= sc
                cut = corr < 0.55 or (Ms is None and corr < 0.8) or (inl < 0.15 and corr < 0.8)
            rec["M"], rec["cut"], rec["gap"] = M, bool(cut or gap), bool(gap)
            prev_g, prev_hist, last_t = g, hist, t
            self.arrival[idx] = arr
            self.n_recs += 1
            if self.first_t is None:
                self.first_t = t
            self.last_t = t
            self.det_q.put(rec)
            self.recs.append(rec)
            self.proc_ms.append((time.time() - t0) * 1000)
            self._overlay(rec, idx, arr)

    def _overlay(self, rec, idx, arr):
        W, H = rec["W"], rec["H"]
        best, score = None, -1
        ball = max(rec["balls"], key=lambda b: b[0]) if rec["balls"] else None
        for p in rec["persons"]:
            x1, y1, x2, y2 = p["box"]
            s = (y2 - y1) / H
            if ball is not None:
                bx, by = (ball[1][0] + ball[1][2]) / 2, (ball[1][1] + ball[1][3]) / 2
                s += max(0, 0.5 - np.hypot(bx - (x1 + x2) / 2, by - (y1 + y2) / 2) / W)
            if s > score:
                best, score = p, s
        if best is None:
            st = "none"
        else:
            c = best["kp"][:, 2]
            st = "ok" if ((c[[5, 6, 11, 12]] > 0.4).all() and (c[[15, 16]] > 0.3).any()) else "weak"
        # 히스테리시스: 'ok' 는 즉시, 나쁨은 1.5초(약함)/3초(사람 없음) 지속돼야 표시
        now = rec["t"]
        if st != self.track_cand:
            self.track_cand, self.track_cand_since = st, now
        new = self.track_state
        if st == "ok":
            new = "ok"
        elif now - (self.track_cand_since or now) >= (3.0 if st == "none" else 1.5):
            new = "lost" if st == "none" else "weak"
        if new != self.track_state:
            self.track_state = new
            self.emit({"type": "tracking", "state": new, "t": round(now, 2)})
        if idx % 2 == 0:
            msg = {"type": "overlay", "t": round(now, 3), "w": W, "h": H, "lag": round(time.time() - arr, 2), "q": self.inq.qsize()}
            if best is not None:
                msg["kp"] = [[round(float(x), 1), round(float(y), 1), round(float(c), 2)] for x, y, c in best["kp"]]
            if ball is not None:
                msg["ball"] = [round(float(v), 1) for v in ball[1]]
            self.emit(msg)

    # ---------------------------------------------------- end
    def finish(self, timeout=45.0):
        t_end = time.time()
        while not self.inq.empty() and time.time() - t_end < 20:
            time.sleep(0.1)
        time.sleep(0.3)
        self.stop.set()
        self.det_q.put("END")
        self.coach_done.wait(timeout)
        time.sleep(0.2)
        for p in self.procs:
            if p.is_alive():
                p.terminate()
        return self.save()

    def abort(self):
        self.stop.set()
        for p in self.procs:
            if p.is_alive():
                p.terminate()

    def save(self):
        done = [self.shots[n] for n in sorted(self.shots) if self.shots[n].get("result")]
        dur = (self.last_t - self.first_t) if self.first_t is not None else 0
        meta = {"video": None, "video_name": "실시간 세션", "W": self.W, "H": self.H, "fps": self.fps,
                "n_frames": self.n_recs, "duration_s": dur, "height_cm": self.height_cm or 175.0,
                "height_assumed": self.height_cm is None, "live": True,
                "models": {"trigger": f"YOLO26m-pose imgsz{POSE_IMGSZ} + ByteTrack, ball/hoop YOLOv8 imgsz{BALL_IMGSZ}",
                           "refine": f"YOLO26m-pose shooter-crop imgsz{REFINE_IMGSZ}", "wholebody": "RTMW-x 384x288"}}
        result = {"meta": meta, "shots": [s["result"] for s in done], "rejected_candidates": self.ignored}
        json.dump(jsonable(result), open(os.path.join(self.out, "result.json.tmp"), "w"), ensure_ascii=False, indent=1)
        json.dump({"fps": self.fps, "shots": [s["series"] for s in done]}, open(os.path.join(self.out, "series.json"), "w"))
        stats = {"sid": self.sid, "frames": self.n_recs, "dropped": self.dropped, "duration_s": dur,
                 "proc_ms_mean": round(float(np.mean(self.proc_ms)), 1) if self.proc_ms else None,
                 "proc_ms_p95": round(float(np.percentile(self.proc_ms, 95)), 1) if self.proc_ms else None,
                 "shots": [{k: v for k, v in s.items() if k not in ("result", "series")} for s in (self.shots[n] for n in sorted(self.shots))],
                 "ignored": self.ignored}
        json.dump(jsonable(stats), open(os.path.join(self.out, "live.json"), "w"), ensure_ascii=False, indent=1)
        # 요청 시 주석 영상 렌더용: 균일 fps 전체 세션 기록(raw.pkl) + 프레임 목록(frames.txt)
        try:
            full = resample(list(self.recs), self.fps) if len(self.recs) >= 10 else None
            if full:
                with open(os.path.join(self.out, "frames.txt"), "w") as fo:
                    for fr in full["frames"]:
                        fo.write(f"file 'frames/{fr['src']:06d}.jpg'\nduration {1 / self.fps:.6f}\n")
                full["video"] = os.path.join(self.out, "session.mp4")
                full["live_t0"] = full["start"]
                full["start"] = 0.0
                pickle.dump(full, open(os.path.join(self.out, "raw.pkl"), "wb"))
        except Exception:
            self.log("raw save error\n" + traceback.format_exc())
        os.replace(os.path.join(self.out, "result.json.tmp"), os.path.join(self.out, "result.json"))
        return stats
