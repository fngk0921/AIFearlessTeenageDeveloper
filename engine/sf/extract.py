"""Pass 1: per-frame inference (pose + tracking, ball/hoop detection, camera motion, scene cuts).
Results are cached so the analysis pass can be re-run quickly."""
import os, pickle, time
import numpy as np
import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
WEIGHTS = os.path.join(os.path.dirname(HERE), "weights")


def ball_color(frame_bgr, xy):
    """fraction of basketball-coloured (orange/red, saturated) pixels inside the inner circle of a box."""
    x1, y1, x2, y2 = xy
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    r = max(2, int(min(x2 - x1, y2 - y1) * 0.35))
    H, W = frame_bgr.shape[:2]
    xa, xb, ya, yb = max(0, int(cx - r)), min(W, int(cx + r) + 1), max(0, int(cy - r)), min(H, int(cy + r) + 1)
    if xb <= xa or yb <= ya:
        return 0.0
    patch = cv2.cvtColor(frame_bgr[ya:yb, xa:xb], cv2.COLOR_BGR2HSV)
    yy, xx = np.mgrid[ya:yb, xa:xb]
    m = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    h = patch[..., 0][m].astype(int); sat = patch[..., 1][m]; v = patch[..., 2][m]
    if len(h) == 0:
        return 0.0
    return float((((h <= 22) | (h >= 168)) & (sat > 90) & (v > 50)).mean())


def augment_colors(data, log=print):
    """add colour score to cached ball candidates (for caches made before colour was stored)."""
    cap = cv2.VideoCapture(data["video"])
    if data.get("start", 0) > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, data["start"] * 1000)
    for rec in data["frames"]:
        ok, frame = cap.read()
        if not ok:
            break
        rec["ball_color"] = [ball_color(frame, xy) for _, xy in rec["balls"]]
    cap.release()
    data["has_color"] = True
    return data


def _flow_motion(prev_g, cur_g, mask):
    """Similarity transform prev->cur on downscaled gray frames (background only)."""
    pts = cv2.goodFeaturesToTrack(prev_g, maxCorners=400, qualityLevel=0.01, minDistance=7, mask=mask)
    if pts is None or len(pts) < 12:
        return None, 0.0
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_g, cur_g, pts, None, winSize=(21, 21), maxLevel=3)
    good = st.reshape(-1) == 1
    if good.sum() < 10:
        return None, 0.0
    M, inl = cv2.estimateAffinePartial2D(pts[good], nxt[good], method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if M is None:
        return None, 0.0
    return M, float(inl.sum()) / max(1, len(pts))


def extract(video, cache_path, pose_weights="yolo26m-pose.pt", ball_weights="best_avishah.pt",
            start=0.0, end=None, ball_imgsz=960, pose_imgsz=640, log=print):
    from ultralytics import YOLO
    pose = YOLO(os.path.join(WEIGHTS, pose_weights))
    ballm = YOLO(os.path.join(WEIGHTS, ball_weights))
    cap = cv2.VideoCapture(video)  # OpenCV applies rotation metadata automatically
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if start > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    frames = []
    prev_g = None
    prev_hist = None
    t0 = time.time()
    idx = 0
    W = H = None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        ts = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        if end is not None and ts > end:
            break
        H, W = frame.shape[:2]
        rec = {"i": idx, "t": ts}
        # --- pose + ByteTrack
        r = pose.track(frame, persist=True, tracker="bytetrack.yaml", imgsz=pose_imgsz, conf=0.25,
                       verbose=False)[0]
        persons = []
        if r.boxes is not None and len(r.boxes):
            ids = r.boxes.id.cpu().numpy().astype(int) if r.boxes.id is not None else -np.arange(1, len(r.boxes) + 1)
            boxes = r.boxes.xyxy.cpu().numpy()
            confs = r.boxes.conf.cpu().numpy()
            kxy = r.keypoints.xy.cpu().numpy()
            kc = r.keypoints.conf.cpu().numpy() if r.keypoints.conf is not None else np.ones(kxy.shape[:2])
            for j in range(len(boxes)):
                persons.append({"id": int(ids[j]), "box": boxes[j].astype(np.float32), "conf": float(confs[j]),
                                "kp": np.concatenate([kxy[j], kc[j][:, None]], 1).astype(np.float32)})
        rec["persons"] = persons
        # --- ball / hoop
        b = ballm(frame, imgsz=ball_imgsz, conf=0.08, verbose=False)[0]
        balls, hoops = [], []
        for c, s, xy in zip(b.boxes.cls.cpu().numpy(), b.boxes.conf.cpu().numpy(), b.boxes.xyxy.cpu().numpy()):
            (balls if int(c) == 0 else hoops).append((float(s), xy.astype(np.float32)))
        rec["balls"], rec["hoops"] = balls, hoops
        rec["ball_color"] = [ball_color(frame, xy) for _, xy in balls]
        # --- camera motion + scene cut (downscaled)
        sc = 360.0 / max(W, H)
        small = cv2.resize(frame, (int(W * sc), int(H * sc)))
        g = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [30, 32], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        cut = False
        M = None
        if prev_g is not None:
            corr = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL)
            mask = np.full(g.shape, 255, np.uint8)
            for p in persons:
                x1, y1, x2, y2 = (p["box"] * sc).astype(int)
                mask[max(0, y1):y2, max(0, x1):x2] = 0
            Ms, inl = _flow_motion(prev_g, g, mask)
            if Ms is not None:
                M = Ms.copy()
                M[:, 2] /= sc  # to full-res
            cut = corr < 0.55 or (Ms is None and corr < 0.8) or (inl < 0.15 and corr < 0.8)
            rec["hist_corr"] = float(corr)
            rec["inlier"] = float(inl)
        rec["M"] = M  # prev->cur, full-res pixels (2x3) or None
        rec["cut"] = bool(cut)
        prev_g, prev_hist = g, hist
        frames.append(rec)
        idx += 1
        if idx % 100 == 0:
            el = time.time() - t0
            log(f"  [extract] {idx} frames, {el:.1f}s ({idx/el:.2f} fps)")
    cap.release()
    el = time.time() - t0
    data = {"video": os.path.abspath(video), "fps": fps, "W": W, "H": H, "start": start,
            "frames": frames, "extract_sec": el, "has_color": True, "nframes_total": nframes}
    with open(cache_path, "wb") as f:
        pickle.dump(data, f)
    log(f"  [extract] done: {len(frames)} frames in {el:.1f}s")
    return data
