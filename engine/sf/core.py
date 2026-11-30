"""Pass 2: ball tracking, possession, shot-attempt state machine, phase segmentation, metrics."""
import numpy as np

G = 9.81
RIM_H_M = 3.05
RIM_DIAM_M = 0.45
# COCO-17 keypoints
NOSE, LEYE, REYE, LEAR, REAR, LSHO, RSHO, LELB, RELB, LWRI, RWRI, LHIP, RHIP, LKNE, RKNE, LANK, RANK = range(17)


# ----------------------------------------------------------------- helpers
def nanmean_pts(arr, conf, thr=0.0):
    """arr (...,n,2), conf (...,n) -> mean of points with conf>thr (nan if none)."""
    w = (conf > thr).astype(float)
    s = w.sum(-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = (arr * w[..., None]).sum(-2) / s[..., None]
    m[s == 0] = np.nan
    return m


def interp_nan(y):
    y = np.asarray(y, float).copy()
    ok = np.isfinite(y)
    if ok.sum() == 0:
        return y
    if ok.sum() == 1:
        y[:] = y[ok][0]
        return y
    idx = np.arange(len(y))
    y[~ok] = np.interp(idx[~ok], idx[ok], y[ok])
    return y


def smooth(y, w=3):
    y = interp_nan(y)
    if len(y) < w or not np.isfinite(y).all():
        return y
    k = np.ones(w) / w
    yp = np.pad(y, (w // 2, w // 2), mode="edge")
    return np.convolve(yp, k, mode="valid")


def angle3(a, b, c):
    """angle at b (deg) for arrays (...,2)."""
    v1, v2 = a - b, c - b
    n = np.linalg.norm(v1, axis=-1) * np.linalg.norm(v2, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        cs = (v1 * v2).sum(-1) / n
    return np.degrees(np.arccos(np.clip(cs, -1, 1)))


def M3(M):
    A = np.eye(3)
    if M is not None:
        A[:2] = M
    return A


def metric(value, unit, status="measured", conf=1.0, note="", pm=None, label=""):
    d = {"label": label, "value": None if value is None or (isinstance(value, float) and not np.isfinite(value)) else
         (round(float(value), 1) if isinstance(value, (float, np.floating, int, np.integer)) else value),
         "unit": unit, "status": status, "confidence": round(float(np.clip(conf, 0, 1)), 2), "note": note}
    if pm is not None:
        d["plus_minus"] = round(float(pm), 1)
    if d["value"] is None and status != "unavailable":
        d["status"] = "unavailable"
    return d


# ----------------------------------------------------------------- main analysis
class Analyzer:
    def __init__(self, data, shooter_height_cm=None, rim_box=None, shot_distance_m=None, log=print):
        self.d = data
        self.fps = float(data["fps"])
        self.dt = 1.0 / self.fps
        self.frames = data["frames"]
        self.F = len(self.frames)
        self.t = np.array([data.get("start", 0.0) + k / self.fps for k in range(self.F)])
        self.W, self.H = data["W"], data["H"]
        self.height_cm = shooter_height_cm or 175.0
        self.height_assumed = shooter_height_cm is None
        self.rim_box = rim_box
        self.shot_distance_m = shot_distance_m
        self.log = log

    # -------------------------------------------------- persons
    def build_persons(self):
        ids = sorted({p["id"] for f in self.frames for p in f["persons"]})
        self.pid = {i: n for n, i in enumerate(ids)}
        P = len(ids)
        self.kp = np.full((P, self.F, 17, 3), np.nan, np.float32)
        self.box = np.full((P, self.F, 4), np.nan, np.float32)
        for k, f in enumerate(self.frames):
            for p in f["persons"]:
                n = self.pid[p["id"]]
                self.kp[n, k] = p["kp"]
                self.box[n, k] = p["box"]
        self.kconf = np.nan_to_num(self.kp[..., 2], nan=0.0)

    # -------------------------------------------------- segments & stabilization
    def build_segments(self):
        cuts = [0] + [k for k in range(1, self.F) if self.frames[k]["cut"]] + [self.F]
        self.segments = [(a, b) for a, b in zip(cuts[:-1], cuts[1:]) if b - a >= 5]
        self.seg_of = np.full(self.F, -1, int)
        for s, (a, b) in enumerate(self.segments):
            self.seg_of[a:b] = s
        # A[k]: ref(segment start)->frame k ; Ainv: frame k -> ref
        self.A = np.zeros((self.F, 3, 3))
        for a, b in self.segments:
            self.A[a] = np.eye(3)
            for k in range(a + 1, b):
                self.A[k] = M3(self.frames[k]["M"]) @ self.A[k - 1]
        for k in range(self.F):
            if not self.A[k].any():
                self.A[k] = np.eye(3)
        self.Ainv = np.linalg.inv(self.A)
        # camera motion magnitude per frame (px)
        self.cam_motion = np.array([0.0 if f["M"] is None else float(np.hypot(*f["M"][:, 2])) for f in self.frames])

    def to_ref(self, pt, k):
        p = self.Ainv[k] @ np.array([pt[0], pt[1], 1.0])
        return p[:2]

    def from_ref(self, pt, k):
        p = self.A[k] @ np.array([pt[0], pt[1], 1.0])
        return p[:2]

    def to_ref_many(self, pts, ks):
        out = np.full((len(ks), 2), np.nan)
        for n, (p, k) in enumerate(zip(pts, ks)):
            if np.all(np.isfinite(p)):
                out[n] = self.to_ref(p, k)
        return out

    # -------------------------------------------------- hoop
    def build_hoop(self):
        self.hoop_frame = np.full((self.F, 4), np.nan)  # per-frame hoop box in frame coords (smoothed)
        self.hoop_ref = {}
        for s, (a, b) in enumerate(self.segments):
            if self.rim_box is not None:
                self.hoop_frame[a:b] = self.rim_box
                refs = [np.r_[self.to_ref(self.rim_box[:2], k), self.to_ref(self.rim_box[2:], k)] for k in range(a, b)]
                self.hoop_ref[s] = {"box": np.median(refs, 0), "n": b - a, "source": "user --rim"}
                continue
            refs = []
            for k in range(a, b):
                hs = [h for h in self.frames[k]["hoops"] if h[0] >= 0.35]
                if hs:
                    c, xy = max(hs, key=lambda h: h[0])
                    self.hoop_frame[k] = xy
                    refs.append(np.r_[self.to_ref(xy[:2], k), self.to_ref(xy[2:], k)])
            if len(refs) >= max(5, 0.1 * (b - a)):
                self.hoop_ref[s] = {"box": np.median(np.array(refs), 0), "n": len(refs), "source": "detector"}
                # fill frames without detection by projecting the ref box
                for k in range(a, b):
                    if not np.isfinite(self.hoop_frame[k]).all():
                        hb = self.hoop_ref[s]["box"]
                        self.hoop_frame[k] = np.r_[self.from_ref(hb[:2], k), self.from_ref(hb[2:], k)]

    # -------------------------------------------------- ball tracking
    def track_ball(self):
        F = self.F
        self.ball_obs = np.full((F, 3), np.nan)   # x,y,r (frame coords), observed only
        self.ball_conf = np.zeros(F)
        r_recent = {}
        for s, (a, b) in enumerate(self.segments):
            # typical in-hand ball radius in this segment (for fist/head false-positive rejection)
            rr = [max(2.0, ((xy[2] - xy[0]) + (xy[3] - xy[1])) / 4) for k in range(a, b) for c, xy in self.frames[k]["balls"] if c >= 0.6
                  and self._near_wrist(((xy[0] + xy[2]) / 2, (xy[1] + xy[3]) / 2), k, 0.8)]
            if len(rr) >= 5:
                r_recent[s] = float(np.percentile(rr, 80))
            # static-ball rejection: candidates that stay put (ref coords) for > 1.5 s away from persons
            cands = {}
            for k in range(a, b):
                lst = []
                cols = self.frames[k].get("ball_color") or [1.0] * len(self.frames[k]["balls"])
                for (c, xy), col in zip(self.frames[k]["balls"], cols):
                    if c < 0.12 or col < 0.2:  # not basketball coloured (fist, head, shoe ...)
                        continue
                    cx, cy = (xy[0] + xy[2]) / 2, (xy[1] + xy[3]) / 2
                    r = max(2.0, ((xy[2] - xy[0]) + (xy[3] - xy[1])) / 4)
                    if col < 0.4 and self._is_hand_fp((cx, cy), r, k, None):
                        continue
                    lst.append((c, np.array([cx, cy]), r, self.to_ref((cx, cy), k)))
                cands[k] = lst
            static = {}
            allc = [(k, n, cd) for k in cands for n, cd in enumerate(cands[k])]
            for k, n, cd in allc:
                if self._near_wrist(cd[1], k, 1.0):
                    continue
                cnt = 0
                wa, wb = max(a, k - int(1.5 * self.fps)), min(b, k + int(1.5 * self.fps))
                for k2 in range(wa, wb):
                    if any(np.linalg.norm(c2[3] - cd[3]) < max(6, 0.8 * cd[2]) for c2 in cands[k2]):
                        cnt += 1
                if (wb - wa) >= 1.0 * self.fps and cnt > 0.55 * (wb - wa):
                    static[(k, n)] = True
            last_k, last_p, vel = None, None, np.zeros(2)
            for k in range(a, b):
                lst = [(n, cd) for n, cd in enumerate(cands[k]) if (k, n) not in static]
                if not lst:
                    continue
                chosen = None
                rref = r_recent.get(s)
                tracking = last_k is not None and k - last_k <= 10
                if tracking:
                    dtk = k - last_k
                    pred = last_p + vel * dtk
                    r_med = np.median([cd[2] for _, cd in lst])
                    gate = 5 * r_med + 1.5 * np.linalg.norm(vel) * dtk + 0.04 * max(self.W, self.H)
                best_s = -9
                for x in lst:
                    c, pt, r, pref = x[1]
                    sc = c
                    if rref:
                        sc -= 0.6 * max(0.0, 1.0 - r / (0.55 * rref))
                    if tracking and np.linalg.norm(pref - pred) < gate:
                        sc += 0.35
                    elif not tracking and self._near_any_person(pt, k, r, 1.0):
                        sc += 0.15
                    if sc > best_s:
                        best_s, chosen = sc, x
                if chosen is not None:
                    in_gate = tracking and np.linalg.norm(chosen[1][3] - pred) < gate
                    if not in_gate and best_s < 0.3:
                        chosen = None
                if chosen is None:
                    continue
                n, (c, pt, r, pref) = chosen
                if last_k is not None and k - last_k <= 10:
                    nv = (pref - last_p) / (k - last_k)
                    vel = 0.5 * vel + 0.5 * nv if k - last_k <= 2 else nv
                else:
                    vel = np.zeros(2)
                last_k, last_p = k, pref
                self.ball_obs[k] = [pt[0], pt[1], r]
                self.ball_conf[k] = c
        self.ball_ref = np.full((F, 2), np.nan)
        for k in range(F):
            if np.isfinite(self.ball_obs[k, 0]):
                self.ball_ref[k] = self.to_ref(self.ball_obs[k, :2], k)
        rs = self.ball_obs[:, 2][np.isfinite(self.ball_obs[:, 2])]
        self.ball_r_med = float(np.median(rs)) if len(rs) else 10.0

    def _near_wrist(self, pt, k, fac):
        for n in range(self.kp.shape[0]):
            if not np.isfinite(self.box[n, k, 0]):
                continue
            tor = self._torso(n, k)
            for j in (LWRI, RWRI):
                if self.kconf[n, k, j] > 0.05 and np.hypot(*(self.kp[n, k, j, :2] - pt)) < fac * tor:
                    return True
        return False

    def _is_hand_fp(self, pt, r, k, r_hand=None):
        """reject 'ball' detections that are really a fist/head: much smaller than a ball at the person's depth
        and sitting on a wrist/head keypoint. (ball diameter 24cm ~ 0.13 x body height)"""
        for n in range(self.kp.shape[0]):
            bx = self.box[n, k]
            if not np.isfinite(bx[0]):
                continue
            exp_r = 0.06 * (bx[3] - bx[1])
            small = r < 0.55 * exp_r or (r_hand is not None and r < 0.75 * r_hand)
            if not small:
                continue
            for j in (LWRI, RWRI, NOSE, LEAR, REAR):
                if self.kconf[n, k, j] > 0.1 and np.hypot(*(self.kp[n, k, j, :2] - pt)) < max(2.5 * r, 0.6 * exp_r):
                    return True
        return False

    def _torso(self, n, k):
        kp = self.kp[n, k]
        c = self.kconf[n, k]
        sh = nanmean_pts(kp[[LSHO, RSHO], :2], c[[LSHO, RSHO]], 0.2)
        hp = nanmean_pts(kp[[LHIP, RHIP], :2], c[[LHIP, RHIP]], 0.2)
        if np.all(np.isfinite(sh)) and np.all(np.isfinite(hp)):
            return max(5.0, float(np.linalg.norm(sh - hp)))
        bx = self.box[n, k]
        return max(5.0, float(bx[3] - bx[1]) * 0.3) if np.isfinite(bx[0]) else 50.0

    def _near_any_person(self, pt, k, r, fac=1.6):
        for n in range(self.kp.shape[0]):
            bx = self.box[n, k]
            if not np.isfinite(bx[0]):
                continue
            mx = (bx[2] - bx[0]) * 0.25 + 2 * r
            if bx[0] - mx <= pt[0] <= bx[2] + mx and bx[1] - mx <= pt[1] <= bx[3] + mx * fac * 0.3:
                return True
        return False

    # -------------------------------------------------- possession / ball state
    def ball_states(self):
        F = self.F
        self.holder = np.full(F, -1)
        self.hand_dist = np.full(F, np.nan)
        self.state = np.array(["none"] * F, dtype=object)
        self.other_ball = np.full((F, 3), np.nan)
        for k in range(F):
            if not np.isfinite(self.ball_obs[k, 0]):
                continue
            pt = self.ball_obs[k, :2]
            best, bd = -1, 1e9
            for n in range(self.kp.shape[0]):
                if not np.isfinite(self.box[n, k, 0]):
                    continue
                tor = self._torso(n, k)
                wr = self.kp[n, k, [LWRI, RWRI], :2]
                wc = self.kconf[n, k, [LWRI, RWRI]]
                ds = [np.linalg.norm(pt - w) for w, c in zip(wr, wc) if c > 0.05]
                d = (min(ds) / tor) if ds else 9.0
                bx = self.box[n, k]
                sh_y = np.nanmean([self.kp[n, k, j, 1] for j in (LSHO, RSHO) if self.kconf[n, k, j] > 0.1] or [bx[1] + 0.2 * (bx[3] - bx[1])])
                # inside body silhouette between shoulders and hips (e.g. ball held at chest, hidden wrists)
                inbox = (bx[0] <= pt[0] <= bx[2]) and (sh_y - 0.3 * tor <= pt[1] <= bx[1] + 0.62 * (bx[3] - bx[1]))
                if inbox:
                    d = min(d, 0.9)
                if d < bd:
                    best, bd = n, d
            self.hand_dist[k] = bd
            if bd < 0.65:
                self.holder[k] = best
                self.state[k] = "hand"
            else:
                self.state[k] = "flight"
        # hidden frames: in-hand if bracketed by same holder or the ball reappears in a flight right after a hand
        for k in range(F):
            if self.state[k] == "none":
                self.state[k] = "hidden"
        # hidden ball held in front of the body (back view): wrists together at torso level,
        # and the same person is seen holding the ball within 1.5 s after.
        win = int(1.5 * self.fps)
        for k in range(F - 1, -1, -1):
            if self.state[k] not in ("hidden", "flight"):
                continue
            nxt = [k2 for k2 in range(k + 1, min(F, k + win)) if self.state[k2] in ("hand", "hidden_hand")]
            if not nxt or self.seg_of[nxt[0]] != self.seg_of[k]:
                continue
            n = self.holder[nxt[0]]
            c = self.kconf[n, k]
            if c[LWRI] < 0.05 or c[RWRI] < 0.05 or not np.isfinite(self.box[n, k, 0]):
                continue
            tor = self._torso(n, k)
            wd = np.linalg.norm(self.kp[n, k, LWRI, :2] - self.kp[n, k, RWRI, :2])
            kn_y = np.nanmean(self.kp[n, k, [LKNE, RKNE], 1])
            sh_y = np.nanmean(self.kp[n, k, [LSHO, RSHO], 1])
            wy = np.mean(self.kp[n, k, [LWRI, RWRI], 1])
            if wd < 0.75 * tor and sh_y - 0.5 * tor < wy < kn_y:
                if self.state[k] == "flight":
                    # a visible ball far from this person's hands while they clearly hold something -> other (spare) ball
                    if self._near_wrist(self.ball_obs[k, :2], k, 1.5):
                        continue
                    self.other_ball[k] = self.ball_obs[k]
                    self.ball_obs[k] = np.nan
                    self.ball_ref[k] = np.nan
                self.state[k] = "hidden_hand"
                self.holder[k] = n

    # -------------------------------------------------- parabola fit
    @staticmethod
    def _fit(ts, xs, ys):
        A = np.vstack([ts ** 2, ts, np.ones_like(ts)]).T
        cy, *_ = np.linalg.lstsq(A, ys, rcond=None)
        B = np.vstack([ts, np.ones_like(ts)]).T
        cx, *_ = np.linalg.lstsq(B, xs, rcond=None)
        res = np.sqrt(np.mean((A @ cy - ys) ** 2 + (B @ cx - xs) ** 2))
        return cx, cy, res

    @staticmethod
    def _fit_prior(ts, xs, ys, a):
        """parabola with known image-plane gravity a (px/s^2)."""
        B = np.vstack([ts, np.ones_like(ts)]).T
        (b, c), *_ = np.linalg.lstsq(B, ys - a * ts ** 2, rcond=None)
        cx, *_ = np.linalg.lstsq(B, xs, rcond=None)
        cy = np.array([a, b, c])
        res = np.sqrt(np.mean((np.polyval(cy, ts) - ys) ** 2 + (B @ cx - xs) ** 2))
        return cx, cy, res

    def body_px_at(self, n, k):
        k0 = max(self.segments[self.seg_of[k]][0], k - int(1.5 * self.fps))
        kp, c = self.kp[n, k0:k + 1], self.kconf[n, k0:k + 1]
        head = nanmean_pts(kp[:, [NOSE, LEYE, REYE, LEAR, REAR], :2], c[:, [NOSE, LEYE, REYE, LEAR, REAR]], 0.05)
        ank = nanmean_pts(kp[:, [LANK, RANK], :2], c[:, [LANK, RANK]], 0.05)
        hh = (ank[:, 1] - head[:, 1]); hh = hh[np.isfinite(hh)]
        if len(hh) >= 3:
            return float(np.percentile(hh, 85)) * 1.10
        bx = self.box[n, k0:k + 1]
        return float(np.nanmedian(bx[:, 3] - bx[:, 1])) * 0.95

    def g_px(self, n, k):
        """image-plane gravity (px/s^2) at the person's depth."""
        return G * self.body_px_at(n, k) / (self.height_cm / 100.0)

    def flight_runs(self):
        """runs of 'flight' observations allowing short hidden gaps; within one segment."""
        runs = []
        for s, (a, b) in enumerate(self.segments):
            cur = []
            gap = 0
            for k in range(a, b):
                st = self.state[k]
                if st == "flight":
                    cur.append(k)
                    gap = 0
                elif st == "hidden" and cur:
                    gap += 1
                    if gap > 6:
                        runs.append(cur); cur = []; gap = 0
                else:
                    if cur:
                        runs.append(cur)
                    cur, gap = [], 0
            if cur:
                runs.append(cur)
        return [r for r in runs if len(r) >= 2]

    # -------------------------------------------------- shot detection
    def detect_shots(self):
        self.shots, self.rejected = [], []
        for run in self.flight_runs():
            s = self.seg_of[run[0]]
            a, b = self.segments[s]
            ka = run[0]
            # holder before flight
            P, k_hand = -1, None
            for k in range(ka - 1, max(a, ka - int(0.7 * self.fps)) - 1, -1):
                if self.state[k] == "hand":
                    P, k_hand = self.holder[k], k
                    break
            ts_all = self.t[run] - self.t[ka]
            pts = self.ball_ref[run]
            # incremental parabola fit on the rising/early part
            use = min(len(run), 5)
            exit_top = (self.ball_obs[run[-1], 1] < 0.15 * self.H and self.ball_obs[run[-1], 1] < self.ball_obs[run[0], 1]
                        and P >= 0)
            if len(run) < 4 and not exit_top:
                continue
            if len(run) < 5 and P >= 0:
                cx, cy, res = self._fit_prior(ts_all[:use], pts[:use, 0], pts[:use, 1], 0.5 * self.g_px(P, ka))
            else:
                cx, cy, res = self._fit(ts_all[:use], pts[:use, 0], pts[:use, 1])
            thr = max(2.5 * self.ball_r_med, 0.015 * max(self.W, self.H))
            for j in range(use, len(run)):
                px = np.polyval(cx, ts_all[j]); py = np.polyval(cy, ts_all[j])
                if np.hypot(px - pts[j, 0], py - pts[j, 1]) > 1.5 * thr:
                    break
                use = j + 1
                cx, cy, res = self._fit(ts_all[:use], pts[:use, 0], pts[:use, 1])
            # extend with later flight observations in the same segment (ball left the frame / short occlusion)
            later = [k for k in range(run[-1] + 1, min(b, ka + int(2.5 * self.fps)))
                     if self.state[k] == "flight" and np.isfinite(self.ball_ref[k, 0])]
            ext = list(run[:use])
            if use == len(run) and cy[0] > 0:
                for k in later:
                    tt = self.t[k] - self.t[ka]
                    px = np.polyval(cx, tt); py = np.polyval(cy, tt)
                    tol = 4 * thr if len(ext) == use else 1.5 * thr
                    if np.hypot(px - self.ball_ref[k, 0], py - self.ball_ref[k, 1]) > tol:
                        if len(ext) > use:
                            break
                        continue
                    ext.append(k)
                    te = self.t[ext] - self.t[ka]
                    cx, cy, res = self._fit(te, self.ball_ref[ext, 0], self.ball_ref[ext, 1])
                use = len(ext)
            run_fit = ext
            a2, b2 = cy[0], cy[1]
            vy0 = b2  # px/s at t=0 (image y down)
            info = {"run": run, "k_first": ka, "n_fit": use, "fit_res": res}
            # person fallback when ball hidden before flight (back view): nearest wrist to back-extrapolated path
            if P < 0:
                bestd = 1e9
                for n in range(self.kp.shape[0]):
                    for k in range(max(a, ka - int(0.4 * self.fps)), ka + 1):
                        if not np.isfinite(self.box[n, k, 0]):
                            continue
                        tt = self.t[k] - self.t[ka]
                        pr = np.array([np.polyval(cx, tt), np.polyval(cy, tt)])
                        for w in (LWRI, RWRI):
                            wr = self.to_ref(self.kp[n, k, w, :2], k)
                            d = np.linalg.norm(wr - pr) / self._torso(n, k)
                            if d < bestd:
                                bestd, P = d, n
                if bestd > 1.2:
                    P = -1
            reason = None
            # rebound / bounce: the ball was already flying (no possession) just before this run
            prev_fl = [k for k in range(max(a, ka - int(0.8 * self.fps)), ka) if self.state[k] == "flight"]
            def _poss(k):
                if self.state[k] == "hidden_hand":
                    return True
                if self.state[k] != "hand":
                    return False
                n = self.holder[k]
                return np.linalg.norm(self.ball_obs[k, :2] - self.ball_obs[ka, :2]) < 1.5 * self._torso(n, k) * max(1, ka - k)
            if prev_fl and not any(_poss(k) for k in range(prev_fl[-1], ka)):
                reason = "rebound_or_bounce(no possession before flight)"
            elif P < 0:
                reason = "no_shooter_near_ball_origin"
            elif use < 4 and not exit_top:
                reason = "too_few_flight_points"
            elif a2 <= 0:
                reason = "not_ballistic(upward_curvature)"
            elif vy0 >= 0:
                reason = "ball_not_going_up(pass/drop/dribble)"
            if reason is None:
                # apex must be above shooter head
                t_ap = -b2 / (2 * a2)
                y_ap = np.polyval(cy, t_ap)
                head_y = self._head_ref(P, ka)
                hoop = self.hoop_ref.get(s)
                near_hoop = False
                if hoop is not None:
                    hb = hoop["box"]; hw = hb[2] - hb[0]
                    hc = np.array([(hb[0] + hb[2]) / 2, (hb[1] + hb[3]) / 2])
                    obs_after = [k for k in range(ka, min(b, ka + int(3.0 * self.fps))) if np.isfinite(self.ball_ref[k, 0])]
                    dmin = min([np.linalg.norm(self.ball_ref[k] - hc) for k in obs_after] + [1e9])
                    tt = np.linspace(0, 2.5, 200)
                    dpar = np.min(np.hypot(np.polyval(cx, tt) - hc[0], np.polyval(cy, tt) - hc[1]))
                    near_hoop = dmin < 2.5 * hw or dpar < 2.0 * hw
                    info["hoop_min_dist_w"] = float(min(dmin, dpar) / hw)
                if np.isfinite(head_y) and y_ap > head_y:
                    reason = "apex_below_head(pass?)"
                elif hoop is not None and not near_hoop:
                    steep = abs(b2) > 1.2 * abs(cx[0])
                    if exit_top and steep:
                        info["offscreen_hoop"] = True  # steep shot leaving the top of the frame toward an off-screen hoop
                    else:
                        reason = "trajectory_not_toward_hoop(pass?)"
            if reason:
                self.rejected.append({"t": round(float(self.t[ka]), 2), "reason": reason, "person": int(P)})
                continue
            shot = {"offscreen_hoop": bool(info.get("offscreen_hoop")), "exit_top": bool(exit_top and use < 5), "seg": int(s), "P": int(P), "k_first": ka, "k_hand": k_hand, "run": run, "run_fit": run_fit, "cx": cx, "cy": cy,
                    "t_first": float(self.t[ka]), "n_fit": use, "fit_res": float(res)}
            if self.shots and shot["t_first"] - self.shots[-1]["t_first"] < 0.8 and self.shots[-1]["seg"] == s:
                continue
            self.shots.append(shot)
        self._pump_fakes()

    def _head_ref(self, n, k):
        c = self.kconf[n, k]
        hp = nanmean_pts(self.kp[n, k, [NOSE, LEYE, REYE, LEAR, REAR], :2], c[[NOSE, LEYE, REYE, LEAR, REAR]], 0.05)
        if not np.all(np.isfinite(hp)):
            return np.nan
        return self.to_ref(hp, k)[1]

    def _pump_fakes(self):
        """ball held above head by a person but no flight follows -> pump fake / cancelled candidate."""
        rel_times = [sh["t_first"] for sh in self.shots]
        k = 0
        while k < self.F:
            n = self.holder[k]
            if n >= 0 and self.state[k] == "hand":
                hy = self.kp[n, k, NOSE, 1] if self.kconf[n, k, NOSE] > 0.05 else np.nan
                if np.isfinite(hy) and self.ball_obs[k, 1] < hy:
                    k2 = k
                    while k2 + 1 < self.F and self.holder[k2 + 1] == n and self.ball_obs[k2 + 1, 1] < self.kp[n, k2 + 1, NOSE, 1]:
                        k2 += 1
                    if (k2 - k) * self.dt >= 0.15 and not any(self.t[k] - 0.3 <= rt <= self.t[k2] + 1.0 for rt in rel_times):
                        self.rejected.append({"t": round(float(self.t[k]), 2), "reason": "pump_fake_or_cancelled(ball overhead, no release)", "person": int(n)})
                    k = k2 + 1
                    continue
            k += 1

    # -------------------------------------------------- per-shot analysis
    def analyze_shots(self):
        out = []
        for i, sh in enumerate(self.shots):
            try:
                out.append(self._analyze_one(i, sh))
            except Exception as e:  # keep going
                import traceback
                traceback.print_exc()
                out.append({"shot": i + 1, "error": str(e)})
        self.results = out
        return out

    def _series(self, n, idxs, k0, k1):
        return self.kp[n, k0:k1][:, idxs]

    def _analyze_one(self, i, sh):
        P, s = sh["P"], sh["seg"]
        a, b = self.segments[s]
        fps, dt = self.fps, self.dt
        ka = sh["k_first"]
        cx, cy = sh["cx"], sh["cy"]
        t_ka = self.t[ka]
        notes = []
        # ---- shooting hand: higher wrist (in image) around first flight frame
        kh = sh["k_hand"]
        if kh is not None and np.isfinite(self.ball_obs[kh, 0]):
            wd = [np.hypot(*(self.kp[P, kh, w, :2] - self.ball_obs[kh, :2])) if self.kconf[P, kh, w] > 0.05 else np.inf for w in (LWRI, RWRI)]
            right = wd[1] <= wd[0]
        else:
            kk = max(a, ka - 2)
            wy = [self.kp[P, kk, w, 1] if self.kconf[P, kk, w] > 0.05 else np.inf for w in (LWRI, RWRI)]
            right = wy[1] <= wy[0]
        WR, EL, SH, HI, KN, AN = (RWRI, RELB, RSHO, RHIP, RKNE, RANK) if right else (LWRI, LELB, LSHO, LHIP, LKNE, LANK)
        hand_name = "오른손" if right else "왼손"
        # ---- release: argmin distance between back-extrapolated parabola and shooting wrist (ref coords)
        k_lo = max(a, ka - int(0.4 * fps))
        if sh["k_hand"] is not None:
            k_lo = max(k_lo, sh["k_hand"] - 2)
        wr_ref = np.full((ka - k_lo + 1, 2), np.nan)
        for j, k in enumerate(range(k_lo, ka + 1)):
            if self.kconf[P, k, WR] > 0.02:
                wr_ref[j] = self.to_ref(self.kp[P, k, WR, :2], k)
        rel_status = "measured"
        if np.isfinite(wr_ref[:, 0]).sum() >= 2:
            xs = interp_nan(wr_ref[:, 0]); ys = interp_nan(wr_ref[:, 1])
            t_lo = self.t[kh] if (kh is not None and ka - kh <= 4) else self.t[k_lo]
            tg = np.arange(t_lo, self.t[ka] + 1e-9, 0.002)
            wx = np.interp(tg, self.t[k_lo:ka + 1], xs); wyy = np.interp(tg, self.t[k_lo:ka + 1], ys)
            # ball center sits ~1 radius beyond wrist (fingers) -> offset upward
            off = 1.0 * self.ball_r_med
            px = np.polyval(cx, tg - t_ka); py = np.polyval(cy, tg - t_ka)
            dd = np.hypot(px - wx, py - (wyy - off))
            t_rel = float(tg[np.argmin(dd)])
            rel_gap = float(np.min(dd)) / self.ball_r_med
            if rel_gap > 4:
                rel_status = "inferred"
                notes.append("릴리즈 순간 손목-공 거리가 커서(가림/추정) 릴리즈 시점은 포물선 역추정 위주")
        else:
            t_rel = float(self.t[ka] - 0.5 * dt)
            rel_status = "inferred"
            notes.append("손목이 안 보여 릴리즈 시점은 첫 비행 프레임 반 프레임 전으로 가정")
        if self.state[ka - 1] == "hidden" if ka - 1 >= a else False:
            notes.append("릴리즈 직전 공이 가려짐 → 공이 다시 보인 뒤 포물선을 거꾸로 이어 릴리즈 계산")
            rel_status = "inferred"
        k_rel = int(np.clip(round((t_rel - self.t[0]) * fps), a, b - 1))
        # ---- body scale (standing height px)
        w0, w1 = max(a, k_rel - int(2.5 * fps)), max(a + 1, k_rel - int(0.15 * fps))
        head = nanmean_pts(self.kp[P, w0:w1, [NOSE, LEYE, REYE, LEAR, REAR], :2].transpose(0, 1, 2) if False else
                           self.kp[P, w0:w1][:, [NOSE, LEYE, REYE, LEAR, REAR], :2],
                           self.kconf[P, w0:w1][:, [NOSE, LEYE, REYE, LEAR, REAR]], 0.05)
        ank = nanmean_pts(self.kp[P, w0:w1][:, [LANK, RANK], :2], self.kconf[P, w0:w1][:, [LANK, RANK]], 0.05)
        hh = (ank[:, 1] - head[:, 1])
        hh = hh[np.isfinite(hh)]
        if len(hh) >= 3:
            body_px = float(np.percentile(hh, 85)) * 1.10
        else:
            bxh = self.box[P, w0:w1, 3] - self.box[P, w0:w1, 1]
            body_px = float(np.nanmedian(bxh)) * 0.95
            notes.append("발목/머리 키포인트 부족 → 박스 높이로 키 환산")
        cm_per_px = self.height_cm / body_px
        # ---- view classification
        view, view_info = self._view(P, k_rel, s, body_px)
        # ---- window signals (frame coords, body-relative = camera-motion invariant)
        k0 = max(a, k_rel - int(2.0 * fps)); k1 = min(b, k_rel + int(1.0 * fps))
        kpw = self.kp[P, k0:k1]; kcw = self.kconf[P, k0:k1]
        ank_y = nanmean_pts(kpw[:, [LANK, RANK], :2], kcw[:, [LANK, RANK]], 0.05)[:, 1]
        hip_y = nanmean_pts(kpw[:, [LHIP, RHIP], :2], kcw[:, [LHIP, RHIP]], 0.05)[:, 1]
        ank_y = interp_nan(ank_y)
        wr_both = nanmean_pts(kpw[:, [LWRI, RWRI], :2], kcw[:, [LWRI, RWRI]], 0.02)[:, 1]
        wr_sh = np.where(kcw[:, WR] > 0.02, kpw[:, WR, 1], np.nan)
        # ball (observed, held by shooter) blended into hand signal where available
        bo = self.ball_obs[k0:k1, 1].copy()
        held = (self.holder[k0:k1] == P)
        hand_sig = wr_both.copy()
        hand_sig = smooth(hand_sig, 3)
        rel_hand = (ank_y - hand_sig) / body_px  # body heights above ankle
        rel_wsh = (ank_y - smooth(wr_sh, 3)) / body_px
        rel_hip = (ank_y - smooth(hip_y, 3)) / body_px
        wvis = kcw[:, [LWRI, RWRI]].max(1)
        jr = k_rel - k0
        # ---- set point
        sh_y = smooth(kpw[:, SH, 1], 3)
        nose_y = smooth(nanmean_pts(kpw[:, [NOSE, LEYE, REYE, LEAR, REAR], :2], kcw[:, [NOSE, LEYE, REYE, LEAR, REAR]], 0.02)[:, 1], 3)
        lift0 = max(0, jr - int(1.0 * fps))
        above_sh = [j for j in range(lift0, jr + 1) if smooth(wr_sh, 3)[j] < sh_y[j]]
        set_kind = "pause"
        if above_sh:
            j_as = above_sh[0]
            v = np.gradient(rel_wsh) * fps
            vmax = np.nanmax(v[max(0, j_as - 3):jr + 1]) if jr + 1 > j_as else 0
            j_set = None
            low = [j for j in range(j_as, jr) if v[j] < 0.3 * vmax]
            if low:
                # last low-velocity block before the final push to release (two-motion shots can pause twice)
                j_set = low[-1]
                while j_set - 1 in low:
                    j_set -= 1
            if j_set is None:
                cand = [j for j in range(j_as, jr + 1) if smooth(wr_sh, 3)[j] < nose_y[j]]
                j_set = cand[0] if cand else j_as
                set_kind = "one_motion"
        else:
            j_set = max(0, jr - 2)
            set_kind = "fallback"
            notes.append("셋포인트를 명확히 못 찾아 릴리즈 2프레임 전으로 대체")
        # possession start (gather): first frame of continuous possession (hand / hidden-in-hand) before release
        kk2 = min(k_rel, ka - 1)
        while kk2 - 1 >= k0 and (self.holder[kk2 - 1] == P or (self.state[kk2 - 1] == "hidden" and kk2 - 1 > ka - int(0.25 * fps))):
            kk2 -= 1
        j_pos = kk2 - k0
        # ---- dip bottom (lowest two-hand/ball point after possession, before set)
        d0 = max(0, jr - int(1.5 * fps), j_pos)
        seg_h = rel_hand[d0:j_set + 1]
        j_bot = d0 + int(np.nanargmin(seg_h)) if len(seg_h) else j_set
        # dip start: highest point in the 1 s before the bottom, then the last frame still within 10 % of that amplitude
        lim = max(0, j_bot - int(1.0 * fps), j_pos)
        if j_bot > lim:
            hmax = float(np.nanmax(rel_hand[lim:j_bot + 1]))
            amp = hmax - rel_hand[j_bot]
            j_st = j_bot
            for j in range(j_bot, lim - 1, -1):
                if rel_hand[j] >= rel_hand[j_bot] + 0.9 * amp:
                    j_st = j
                    break
        else:
            j_st, amp = j_bot, 0.0
        no_dip = (rel_hand[j_st] - rel_hand[j_bot]) < 0.015
        if no_dip:
            j_st = j_bot
            notes.append("뚜렷한 딥(공 내림)이 없음 – 캐치/픽업 높이에서 바로 올려 쏨")
        j_g = min(j_st, j_pos)
        # ---- times
        frame_ms = 1000.0 / fps
        def tms(j1, j2):
            return (j2 - j1) * frame_ms
        t_rel_rel = (t_rel - self.t[k0]) * 1000.0  # ms from window start
        dip_down = tms(j_st, j_bot)
        dip_depth = (rel_hand[j_st] - rel_hand[j_bot]) * self.height_cm
        # dip total: from start until hand back at start height
        j_back = None
        for j in range(j_bot, jr + 1):
            if rel_hand[j] >= rel_hand[j_st]:
                j_back = j; break
        dip_total = tms(j_st, j_back) if j_back is not None else None
        set_to_rel = t_rel_rel - j_set * frame_ms
        bot_to_set = tms(j_bot, j_set)
        total = t_rel_rel - j_st * frame_ms
        gather_total = t_rel_rel - j_g * frame_ms
        vis_dip = float(np.mean(wvis[j_st:j_bot + 1])) if j_bot >= j_st else float(wvis[j_bot])
        ball_vis_dip = float(np.mean(np.isfinite(bo[j_st:j_bot + 1]))) if j_bot >= j_st else 0.0
        # ---- knee / hip drop
        knee_l = angle3(kpw[:, LHIP, :2], kpw[:, LKNE, :2], kpw[:, LANK, :2])
        knee_r = angle3(kpw[:, RHIP, :2], kpw[:, RKNE, :2], kpw[:, RANK, :2])
        kc_l = kcw[:, [LHIP, LKNE, LANK]].min(1); kc_r = kcw[:, [RHIP, RKNE, RANK]].min(1)
        knee = np.where((kc_l > 0.3) & (kc_r > 0.3), (knee_l + knee_r) / 2, np.where(kc_l > kc_r, knee_l, knee_r))
        kw0 = max(0, j_st - int(0.3 * fps))
        ks = smooth(knee[kw0:jr + 1], 3)
        j_knee = kw0 + int(np.nanargmin(ks)) if np.isfinite(ks).any() else None
        knee_min = float(np.nanmin(ks)) if np.isfinite(ks).any() else None
        knee_conf = float(np.mean(np.maximum(kc_l, kc_r)[kw0:jr + 1]))
        hip_stand = float(np.nanmax(rel_hip[max(0, j_st - int(0.5 * fps)):j_st + 1])) if j_st >= 0 else np.nan
        hip_min_j = kw0 + int(np.nanargmin(rel_hip[kw0:jr + 1]))
        hip_drop = (hip_stand - rel_hip[hip_min_j]) * self.height_cm
        # ---- elbow
        elb = angle3(kpw[:, SH, :2], kpw[:, EL, :2], kpw[:, WR, :2])
        elb_c = kcw[:, [SH, EL, WR]].min(1)
        elb_set, elb_rel = float(smooth(elb, 3)[j_set]), float(np.interp(t_rel_rel / frame_ms, np.arange(len(elb)), smooth(elb, 3)))
        # elbow flare (back/front view): forearm tilt from vertical, + = elbow outward (away from body midline)
        mid_x = (kpw[:, LSHO, 0] + kpw[:, RSHO, 0]) / 2
        fx = kpw[j_set, EL, 0] - kpw[j_set, WR, 0]; fyv = kpw[j_set, EL, 1] - kpw[j_set, WR, 1]
        outward = np.sign(kpw[j_set, EL, 0] - mid_x[j_set]) * np.sign(fx) if fx != 0 else 0
        flare = float(np.degrees(np.arctan2(abs(fx), max(1e-3, fyv)))) * (1 if outward >= 0 else -1)
        flare_c = float(min(kcw[j_set, EL], kcw[j_set, WR]))
        # ---- stabilized: jump & release height
        ks_idx = np.arange(k0, k1)
        ank_ref = np.full(len(ks_idx), np.nan)
        for j, k in enumerate(ks_idx):
            c = self.kconf[P, k, [LANK, RANK]]
            if c.max() > 0.05:
                p = nanmean_pts(self.kp[P, k, [LANK, RANK], :2], c, 0.05)
                ank_ref[j] = self.to_ref(p, k)[1]
        ank_ref = smooth(ank_ref, 3)
        base_ank = float(np.nanmedian(ank_ref[max(0, j_st - int(0.3 * fps)):j_bot + 1]))
        jw0, jw1 = max(0, jr - int(0.3 * fps)), min(len(ank_ref), jr + int(0.5 * fps))
        jump_curve = (base_ank - ank_ref[jw0:jw1]) * cm_per_px
        jump_max = float(np.nanmax(jump_curve)) if len(jump_curve) else np.nan
        j_jmax = jw0 + int(np.nanargmax(jump_curve)) if len(jump_curve) else jr
        jump_at_rel = float((base_ank - np.interp(t_rel_rel / frame_ms, np.arange(len(ank_ref)), ank_ref)) * cm_per_px)
        cam_mv = float(np.sum(self.cam_motion[max(a, k_rel - int(0.4 * fps)):min(b, k_rel + int(0.5 * fps))]))
        jump_conf = 0.8 if cam_mv < 0.05 * body_px else (0.5 if cam_mv < 0.3 * body_px else 0.25)
        rel_pt = np.array([np.polyval(cx, t_rel - t_ka), np.polyval(cy, t_rel - t_ka)])
        rel_h_cm = (base_ank - rel_pt[1]) * cm_per_px + 0.05 * self.height_cm  # ankle ~5% of height above floor
        # ---- ball flight
        vx = cx[0]; vy = 2 * cy[0] * (t_rel - t_ka) + cy[1]
        rel_ang_img = float(np.degrees(np.arctan2(-vy, abs(vx))))
        t_ap = -cy[1] / (2 * cy[0])
        apex_img_cm = (rel_pt[1] - np.polyval(cy, t_ap)) * cm_per_px
        # ---- hoop-based outcome & physics
        outcome = self._outcome(sh, t_rel, view, P, k_rel)
        phys = self._physics(sh, t_rel, rel_h_cm / 100.0, outcome, P, k_rel, body_px, view)
        # ---- assemble
        pm = frame_ms
        fr_note = f"{fps:.0f}fps → 시간 해상도 ±{pm:.0f}ms"
        back = view in ("back", "front")
        m = {}
        dip_meas = vis_dip > 0.5 and (ball_vis_dip > 0.3 or not back)
        vis_dip = vis_dip if dip_meas else min(vis_dip, 0.45)
        if not dip_meas:
            notes.append("딥 구간에서 공/손목이 몸에 가려 손목 추정 위치로 딥을 계산(추정값)")
        m["dip_down_ms"] = metric(dip_down, "ms", "measured" if dip_meas else "inferred", vis_dip, fr_note + ("" if dip_meas else ", 가려져 추정"), pm, "딥 하강 시간(딥 시작→최저점)")
        m["dip_total_ms"] = metric(dip_total, "ms", "measured" if dip_meas else "inferred", vis_dip, fr_note + " (딥 시작→공이 다시 시작 높이로 복귀)", pm, "딥 전체 시간")
        m["dip_depth_cm"] = metric(dip_depth, "cm", "measured" if dip_meas else "inferred", vis_dip * (0.6 if self.height_assumed else 0.9), "공/양손 높이가 딥 시작 대비 내려간 거리" + (" (키 가정 175cm)" if self.height_assumed else ""), None, "딥 깊이")
        m["dip_bottom_height_rel"] = metric(rel_hand[j_bot] * 100, "% of height", "measured" if dip_meas else "inferred", vis_dip, "딥 최저점에서 손/공의 높이(발목 기준, 키 대비 %). 엉덩이 높이≈50%", None, "딥 최저점 높이")
        m["bottom_to_set_ms"] = metric(bot_to_set, "ms", "measured", float(np.mean(wvis[j_bot:j_set + 1])) if j_set >= j_bot else 0.5, fr_note, pm, "딥 최저점→셋포인트")
        m["set_to_release_ms"] = metric(set_to_rel, "ms", "measured" if rel_status == "measured" else "inferred", 0.7 if set_kind == "pause" else 0.5, fr_note + f", 셋포인트 판정={'정지형' if set_kind=='pause' else '정지 없음(손이 머리 위를 지나는 시점)' if set_kind=='one_motion' else '대체값'}", pm, "셋→릴리즈 시간")
        m["total_shot_ms"] = metric(total, "ms", "measured", 0.7, fr_note + " (딥 시작→릴리즈)", pm, "전체 슈팅 동작 시간")
        m["gather_to_release_ms"] = metric(gather_total, "ms", "inferred", 0.5, "공 소유 시작(캐치/드리블 픽업)→릴리즈. 영상 시작부터 공을 들고 있으면 과대", pm, "캐치→릴리즈")
        m["hip_drop_cm"] = metric(hip_drop, "cm", "measured", knee_conf, "엉덩이 하강량(하체 딥) – 뒷모습에서도 측정 가능", None, "하체 딥(엉덩이 하강)")
        m["knee_angle_min_deg"] = metric(knee_min, "deg", "unreliable" if back else ("measured" if view == "side" else "projected"), knee_conf * (0.3 if back else 0.8 if view == "side" else 0.5),
                                         "2D 투영 각도. 뒤/앞에서 찍으면 무릎 굽힘이 거의 안 보여 과대(덜 굽힌 것처럼) 측정됨 → 엉덩이 하강량 참고" if back else "2D 투영 각도(측면에 가까울수록 정확)", None, "무릎 최소 각도")
        m["knee_vs_ball_dip_sync_ms"] = metric(((j_knee - j_bot) * frame_ms) if j_knee is not None else None, "ms", "measured", knee_conf * 0.7, "+면 무릎 최저점이 공 최저점보다 늦음", pm, "무릎-공 딥 타이밍 차")
        m["elbow_angle_set_deg"] = metric(elb_set, "deg", "projected", float(elb_c[j_set]) * (0.6 if back else 0.8), f"{hand_name} 2D 투영 각도", None, "셋포인트 팔꿈치 각도")
        m["elbow_angle_release_deg"] = metric(elb_rel, "deg", "projected", float(elb_c[min(jr, len(elb_c) - 1)]) * (0.6 if back else 0.8), f"{hand_name} 2D 투영 각도(180=완전히 펴짐)", None, "릴리즈 팔꿈치 각도")
        m["elbow_flare_deg"] = metric(flare if back or view == "diagonal" else None, "deg", "measured" if back else ("projected" if view == "diagonal" else "unavailable"), flare_c * (0.8 if back else 0.4),
                                      "셋포인트에서 팔뚝이 수직에서 기운 각도(+ = 팔꿈치가 바깥으로). 뒤/앞에서만 측정 가능", None, "팔꿈치 벌어짐")
        m["set_height_rel"] = metric(rel_wsh[j_set] * 100, "% of height", "measured", float(wvis[j_set]), "셋포인트 슈팅손 손목 높이(발목 기준, 키 대비 %)", None, "셋포인트 높이")
        m["release_height_cm"] = metric(rel_h_cm, "cm", "measured" if rel_status == "measured" else "inferred", jump_conf * (0.6 if self.height_assumed else 1.0), "바닥 기준 공 중심 높이(키 비례 환산)" + (" (키 가정 175cm)" if self.height_assumed else ""), None, "릴리즈 높이")
        m["release_height_ratio"] = metric(rel_h_cm / self.height_cm * 100, "% of height", "measured" if rel_status == "measured" else "inferred", jump_conf, "릴리즈 높이 / 키", None, "릴리즈 높이(키 대비)")
        m["jump_height_max_cm"] = metric(jump_max, "cm", "measured", jump_conf * (0.6 if self.height_assumed else 1.0), "발목 상승 최대치(손떨림 보정 좌표). 카메라 이동이 크면 부정확", None, "점프 높이(최대)")
        m["jump_at_release_cm"] = metric(jump_at_rel, "cm", "measured", jump_conf, "", None, "릴리즈 순간 점프 높이")
        m["release_vs_jump_apex_ms"] = metric((t_rel_rel - j_jmax * frame_ms), "ms", "measured", jump_conf, "-면 점프 최고점 전에 릴리즈(올라가며), +면 내려오며", pm, "릴리즈-점프 최고점 시차")
        m["release_angle_image_deg"] = metric(rel_ang_img, "deg", "measured" if view == "side" else "unreliable", 0.7 if view == "side" else 0.15,
                                              "화면상 공 발사각. 측면 촬영에서만 실제 발사각과 같음" + ("" if view == "side" else " – 뒤/대각 촬영이라 깊이 방향 이동이 빠져 과대(수직에 가깝게) 측정됨"), None, "발사각(화면 기준)")
        if sh.get("exit_top"):
            m["release_angle_image_deg"]["status"] = "inferred" if view == "side" else "unreliable"
            m["release_angle_image_deg"]["confidence"] = 0.35 if view == "side" else 0.1
            m["release_angle_image_deg"]["note"] += " / 공이 곧바로 화면 위로 나가 2~3개 점 + 중력 가정으로 계산"
        if view == "side" and not sh.get("exit_top"):
            m["arc_apex_above_release_cm"] = metric(apex_img_cm, "cm", "measured", 0.5, "화면 포물선 최고점-릴리즈점 높이차(선수 거리 기준 환산; 공이 멀어지면 과소)", None, "아크 높이(릴리즈 대비)")
        m.update(phys)
        if sh["n_fit"] >= 5:
            g_app = 2 * cy[0] * cm_per_px / 100.0
            slow = view == "side" and g_app < 6.5
            m["gravity_check_mps2"] = metric(g_app, "m/s^2", "measured" if view == "side" else "unreliable", 0.6 if view == "side" else 0.2,
                                             "공 포물선에서 잰 중력가속도(정상≈9.8). 측면 촬영에서 크게 작으면 슬로모션 영상 → 시간 수치 무효" +
                                             (f" ⚠ 슬로모션 의심(약 {np.sqrt(9.81 / max(g_app, 0.1)):.1f}배)" if slow else ""), None, "중력 검증(슬로모션 감지)")
            if slow:
                notes.append(f"⚠ 공 낙하 가속도가 {g_app:.1f}m/s²로 작아 슬로모션 편집 영상으로 보임 → ms 수치는 실제보다 길게 나옴")
        res = {
            "shot": i + 1,
            "shooter_track_id": int(list(self.pid.keys())[P]),
            "shooting_hand": "right" if right else "left",
            "view": view, "view_info": view_info,
            "times_s": {"gather": round(float(self.t[k0 + j_g]), 3), "dip_start": round(float(self.t[k0 + j_st]), 3),
                        "dip_bottom": round(float(self.t[k0 + j_bot]), 3), "set": round(float(self.t[k0 + j_set]), 3),
                        "release": round(float(t_rel), 3), "first_flight_frame": round(float(self.t[ka]), 3)},
            "frames": {"gather": int(k0 + j_g), "dip_start": int(k0 + j_st), "dip_bottom": int(k0 + j_bot), "set": int(k0 + j_set),
                       "release": int(k_rel), "knee_min": int(k0 + j_knee) if j_knee is not None else None},
            "release_status": rel_status,
            "outcome": outcome,
            "metrics": m,
            "notes": notes,
            "scale": {"body_px": round(body_px, 1), "cm_per_px": round(cm_per_px, 3), "height_cm": self.height_cm, "height_assumed": self.height_assumed},
            "fit": {"n_points": sh["n_fit"], "rms_px": round(sh["fit_res"], 1)},
        }
        sh["result"] = res
        return res

    # -------------------------------------------------- view
    def _view(self, P, k, s, body_px):
        c = self.kconf[P, k]
        face = float(np.mean(c[[NOSE, LEYE, REYE]]))
        sh_w = abs(self.kp[P, k, LSHO, 0] - self.kp[P, k, RSHO, 0])
        tor = self._torso(P, k)
        nose = float(c[NOSE])
        if sh_w < 0.4 * tor:
            pose_view = "side"
        elif nose < 0.3 and face < 0.35:
            pose_view = "back"
        else:
            pose_view = "front"
        info = {"face_kp_conf": round(face, 2), "shoulder_width_over_torso": round(float(sh_w / tor), 2)}
        if self.shots and any(sh.get("offscreen_hoop") and sh["P"] == P and abs(sh["k_first"] - k) < self.fps for sh in self.shots):
            info["method"] = "pose_only(visible hoop is not the target)"
            return pose_view, info
        hoop = self.hoop_ref.get(s)
        if hoop is None:
            info["method"] = "pose_only(no hoop)"
            return pose_view, info
        hb = hoop["box"]
        rim_w = hb[2] - hb[0]
        f = max(self.W, self.H) / (2 * np.tan(np.radians(34.5)))  # phone main cam ~26mm equiv (assumed)
        cxi, cyi = self.W / 2, self.H / 2
        bx = self.box[P, k]
        up = self.to_ref(((bx[0] + bx[2]) / 2, bx[3]), k)
        Zp = f * (self.height_cm / 100) / body_px
        Zr = f * RIM_DIAM_M / rim_w
        Xp = (up[0] - cxi) * Zp / f
        Xr = ((hb[0] + hb[2]) / 2 - cxi) * Zr / f
        dz, dx = Zr - Zp, Xr - Xp
        phi = float(np.degrees(np.arctan2(abs(dx), dz)))  # 0 = camera directly behind shooter
        info.update({"method": "hoop_vs_body_scale", "Z_player_m": round(Zp, 2), "Z_rim_m": round(Zr, 2),
                     "est_shot_distance_m": round(float(np.hypot(dx, dz)), 2), "camera_angle_deg": round(phi, 1),
                     "assumption": "카메라 화각 69°(폰 메인) 가정, 림 박스폭=45cm 가정"})
        self._geom = {"D": float(np.hypot(dx, dz)), "dz": dz, "dx": dx}
        if phi < 30:
            v = "back"
        elif phi > 150:
            v = "front"
        elif 60 <= phi <= 120:
            v = "side"
        else:
            v = "diagonal"
        if v == "back" and pose_view == "front":
            v = "front"
        return v, info

    # -------------------------------------------------- outcome
    def _outcome(self, sh, t_rel, view, P, k_rel):
        s = sh["seg"]; a, b = self.segments[s]
        hoop = self.hoop_ref.get(s)
        out = {"result": "unknown", "detail": "골대 미검출 → 성공/실패 판정 불가 (--rim 으로 림 위치 지정 가능)"}
        if hoop is None:
            return out
        if sh.get("offscreen_hoop"):
            return {"result": "unknown", "detail": "공이 화면 위로 나가 화면 밖 골대로 향함 → 성공/실패 판정 불가"}
        hb = hoop["box"]; hw = hb[2] - hb[0]; hh = hb[3] - hb[1]
        y_rim = hb[1] + 0.15 * hh
        cxh = (hb[0] + hb[2]) / 2
        k_s = max(sh["k_first"], k_rel)
        k_e = min(b, k_rel + int(3.5 * self.fps))
        obs = [k for k in range(k_s, k_e) if np.isfinite(self.ball_ref[k, 0])]
        near = [k for k in obs if abs(self.ball_ref[k, 0] - cxh) < 2.0 * hw and abs(self.ball_ref[k, 1] - y_rim) < 2.5 * hh]
        if not near:
            out = {"result": "unknown", "detail": "공이 골대 근처에서 관측되지 않음(화면 밖/가림)"}
            return out
        cross = None
        for k1, k2 in zip(obs[:-1], obs[1:]):
            if k2 - k1 > 8:
                continue
            y1, y2 = self.ball_ref[k1, 1], self.ball_ref[k2, 1]
            if y1 < y_rim <= y2 and abs(self.ball_ref[k1, 0] - cxh) < 2.0 * hw:
                fr = (y_rim - y1) / (y2 - y1)
                xc = self.ball_ref[k1, 0] + fr * (self.ball_ref[k2, 0] - self.ball_ref[k1, 0])
                tc = self.t[k1] + fr * (self.t[k2] - self.t[k1])
                cross = (k1, k2, xc, tc)
                break
        if cross is None:
            out = {"result": "miss", "detail": "공이 림 높이를 위에서 아래로 통과하지 않음(에어볼/림 앞에서 튕김 추정)", "confidence": 0.4}
            # time of closest approach for physics
            kmin = min(near, key=lambda k: np.hypot(self.ball_ref[k, 0] - cxh, self.ball_ref[k, 1] - y_rim))
            out["t_at_rim"] = float(self.t[kmin])
            return out
        k1, k2, xc, tc = cross
        off_w = (xc - cxh) / hw  # in rim widths
        inside = abs(off_w) < 0.42
        # after crossing: does it bounce back above rim, or exit sideways?
        after = [k for k in obs if self.t[k] > tc and self.t[k] < tc + 0.6]
        bounced = any(self.ball_ref[k, 1] < y_rim - 0.3 * hh for k in after)
        below_in = [k for k in after if self.ball_ref[k, 1] > y_rim and abs(self.ball_ref[k, 0] - cxh) < 0.75 * hw]
        if inside and not bounced:
            res, conf = "make", 0.75 if below_in else 0.55
        else:
            res, conf = "miss", 0.6
        out = {"result": res, "confidence": conf, "t_at_rim": float(tc),
               "rim_cross_offset_rim_widths": round(float(off_w), 2), "bounced_up_after_rim": bool(bounced)}
        off_cm = off_w * RIM_DIAM_M * 100
        if view in ("back", "front"):
            sgn = 1 if view == "back" else -1
            lr = off_cm * sgn
            out["left_right_cm"] = round(float(lr), 1)
            out["left_right"] = "가운데" if abs(lr) < 5 else ("오른쪽" if lr > 0 else "왼쪽")
            out["short_long"] = "판정 불가(뒤/앞 촬영은 깊이 방향을 2D로 못 봄)"
        elif view == "side":
            bx = self.box[P, k_rel]
            dirn = np.sign(cxh - self.to_ref(((bx[0] + bx[2]) / 2, bx[3]), k_rel)[0])
            sl = off_cm * dirn
            out["short_long_cm"] = round(float(sl), 1)
            out["short_long"] = "적당" if abs(sl) < 5 else ("길다(long)" if sl > 0 else "짧다(short)")
            out["left_right"] = "판정 불가(측면 촬영)"
        else:
            out["offset_cm_image_axis"] = round(float(off_cm), 1)
            out["note"] = "대각 촬영: 좌우/거리 편차가 섞여 보임"
        out["detail"] = ("림 통과" if res == "make" else ("림 맞고 튀어나옴" if bounced else "림 바깥쪽으로 통과"))
        return out

    # -------------------------------------------------- physics (time of flight)
    def _physics(self, sh, t_rel, rel_h_m, outcome, P, k_rel, body_px, view):
        m = {}
        T = None
        if outcome.get("t_at_rim"):
            T = outcome["t_at_rim"] - t_rel
        if T is None or T <= 0.3 or T > 2.5:
            m["flight_time_to_rim_ms"] = metric(None, "ms", "unavailable", 0, "골대 도달 시점 미관측", None, "림까지 비행시간")
            return m
        dh = RIM_H_M - rel_h_m
        vy0 = (dh + 0.5 * G * T ** 2) / T
        apex = rel_h_m + vy0 ** 2 / (2 * G)
        vy_e = vy0 - G * T
        pm = 1000 / self.fps
        m["flight_time_to_rim_ms"] = metric(T * 1000, "ms", "measured", 0.7, f"±{pm:.0f}ms", pm, "림까지 비행시간")
        # apex error from T uncertainty
        def apex_of(TT):
            v = (dh + 0.5 * G * TT ** 2) / TT
            return rel_h_m + v ** 2 / (2 * G)
        err = abs(apex_of(T + 1 / self.fps) - apex_of(T - 1 / self.fps)) / 2
        m["arc_apex_height_m"] = metric(apex, "m", "inferred", 0.55, f"비행시간·림높이(3.05m)·릴리즈 높이로 물리 계산(거리 불필요), 프레임 오차 ±{err:.2f}m", err, "아크 최고 높이(바닥 기준)")
        m["vertical_launch_speed_mps"] = metric(vy0, "m/s", "inferred", 0.5, "", None, "수직 발사 속도")
        D, src = None, None
        if self.shot_distance_m:
            D, src = self.shot_distance_m, "user --shot-distance-m"
        elif hasattr(self, "_geom"):
            D, src = self._geom["D"], "화각·림/몸 크기로 추정(오차 큼)"
        if D and D > 0.5:
            vx = D / T
            m["release_angle_phys_deg"] = metric(np.degrees(np.arctan2(vy0, vx)), "deg", "inferred", 0.6 if self.shot_distance_m else 0.3,
                                                 f"비행시간+슛거리 {D:.1f}m({src})로 계산. 권장 45~52°", None, "발사각(물리 추정)")
            m["entry_angle_deg"] = metric(np.degrees(np.arctan2(-vy_e, vx)), "deg", "inferred", 0.55 if self.shot_distance_m else 0.25,
                                          f"림 진입각, 슛거리 {D:.1f}m({src}). 권장 ≥45°", None, "림 진입각")
            m["shot_distance_m"] = metric(D, "m", "measured" if self.shot_distance_m else "inferred", 1.0 if self.shot_distance_m else 0.3, src, None, "슛 거리")
        return m

    # -------------------------------------------------- convenience
    def run(self):
        self.build_persons()
        self.build_segments()
        self.build_hoop()
        self.track_ball()
        self.ball_states()
        self.detect_shots()
        return self.analyze_shots()
