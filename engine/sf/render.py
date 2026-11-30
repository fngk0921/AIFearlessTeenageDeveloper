"""Annotated video + keyframes."""
import os, subprocess
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
from .core import LWRI, RWRI

SKEL = [(5, 7), (7, 9), (6, 8), (8, 10), (5, 6), (5, 11), (6, 12), (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (0, 5), (0, 6)]
FONT_CANDIDATES = ["/usr/share/fonts/truetype/sand-box/google/Nanum Gothic/NanumGothic-Bold.ttf",
                   "/usr/share/fonts/truetype/sand-box/google/Nanum Gothic/NanumGothic-Regular.ttf",
                   "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"]


def _font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


PHASE_KO = {"gather": "캐치/소유", "dip": "딥 ↓", "lift": "올리기 ↑", "set": "셋", "release": "릴리즈!", "flight": "비행", "result": "결과"}


def phase_at(A, k):
    """(shot_index, phase) for frame k."""
    for i, r in enumerate(A.results):
        if "error" in r:
            continue
        f = r["frames"]
        k_rel = f["release"]
        end = k_rel + int(2.5 * A.fps)
        if not (f["gather"] - int(0.2 * A.fps) <= k <= end) or A.seg_of[k] != A.seg_of[k_rel]:
            continue
        if k < f["dip_start"]:
            return i, "gather"
        if k <= f["dip_bottom"] and f["dip_bottom"] > f["dip_start"]:
            return i, "dip"
        if k < f["set"]:
            return i, "lift"
        if k < k_rel:
            return i, "set"
        if k <= k_rel + 1:
            return i, "release"
        t_rim = r["outcome"].get("t_at_rim")
        if t_rim and A.t[k] > t_rim:
            return i, "result"
        return i, "flight"
    return None, None


def panel_lines(r):
    m = r["metrics"]
    def g(k, fmt="{:.0f}"):
        x = m.get(k)
        if not x or x["value"] is None:
            return "-"
        s = fmt.format(x["value"])
        if x["status"] in ("inferred",):
            s += "*"
        if x["status"] in ("unreliable",):
            s += "?"
        return s
    o = r["outcome"]
    res = {"make": "성공", "miss": "실패", "unknown": "판정불가"}[o.get("result", "unknown")]
    L = [f"슛 {r['shot']}  결과: {res}",
         f"딥 하강 {g('dip_down_ms')}ms / 깊이 {g('dip_depth_cm')}cm",
         f"최저점→셋 {g('bottom_to_set_ms')}ms",
         f"셋→릴리즈 {g('set_to_release_ms')}ms",
         f"전체(딥→릴리즈) {g('total_shot_ms')}ms",
         f"엉덩이 하강 {g('hip_drop_cm')}cm / 무릎 {g('knee_angle_min_deg')}°",
         f"팔꿈치 셋 {g('elbow_angle_set_deg')}° 릴리즈 {g('elbow_angle_release_deg')}°",
         f"릴리즈 높이 {g('release_height_cm')}cm / 점프 {g('jump_height_max_cm')}cm"]
    if "arc_apex_height_m" in m and m["arc_apex_height_m"]["value"] is not None:
        L.append(f"아크 최고 {g('arc_apex_height_m', '{:.1f}')}m*  비행 {g('flight_time_to_rim_ms')}ms")
    if r["view"] == "side":
        L.append(f"발사각(화면) {g('release_angle_image_deg')}°")
    L.append("* 추정  ? 신뢰낮음")
    return L


def render(A, video, out_mp4, keyframe_dir, max_h=960, log=print, coaches=None, wb=None):
    coaches = coaches or {}
    wb = wb or {}
    cap = cv2.VideoCapture(video)
    if A.d.get("start", 0) > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, A.d["start"] * 1000)
    W, H = A.W, A.H
    sc = min(1.0, max_h / H)
    ow, oh = int(W * sc) // 2 * 2, int(H * sc) // 2 * 2
    strip_h = (int(oh * 0.145) // 2 * 2) if coaches else 0  # timing-bar strip appended below the video
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{ow}x{oh + strip_h}",
                             "-r", f"{A.fps:.4f}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                             "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4], stdin=subprocess.PIPE)
    base = min(oh, ow * 1.78)
    fbig, fmid, fsmall = _font(max(18, int(base * 0.035))), _font(max(14, int(base * 0.024))), _font(max(12, int(base * 0.019)))
    os.makedirs(keyframe_dir, exist_ok=True)
    key_frames = {}
    for i, r in enumerate(A.results):
        if "error" in r:
            continue
        for name in ("dip_start", "dip_bottom", "set", "release"):
            key_frames.setdefault(r["frames"][name], []).append((i, name))
        if i in coaches:
            tl = coaches[i].timeline
            key_frames.setdefault(int(np.argmin(np.abs(np.asarray(A.t) - tl["leg_lowest"]))), []).append((i, "leg_lowest"))
            kf = min(A.F - 1, r["frames"]["release"] + int(round(0.4 * A.fps)))
            key_frames.setdefault(kf, []).append((i, "follow"))
    shooter = {}
    for i, r in enumerate(A.results):
        if "error" not in r:
            shooter[i] = A.shots[i]["P"]
    trail = []
    keyfiles = []
    for k in range(A.F):
        ok, frame = cap.read()
        if not ok:
            break
        si, ph = phase_at(A, k)
        P = shooter.get(si, -1) if si is not None else -1
        img = frame
        th = max(2, int(3 / sc))
        # persons
        for n in range(A.kp.shape[0]):
            if not np.isfinite(A.box[n, k, 0]):
                continue
            kp, c = A.kp[n, k], A.kconf[n, k]
            col = (0, 220, 255) if n == P else (160, 160, 160)
            for a_, b_ in SKEL:
                if c[a_] > 0.05 and c[b_] > 0.05:
                    lc = col if min(c[a_], c[b_]) > 0.4 else tuple(int(x * 0.55) for x in col)  # dim = low-confidence (occluded)
                    cv2.line(img, tuple(kp[a_, :2].astype(int)), tuple(kp[b_, :2].astype(int)), lc, th if n == P else max(1, th // 2), cv2.LINE_AA)
            for j in range(17):
                if c[j] > 0.05:
                    cv2.circle(img, tuple(kp[j, :2].astype(int)), th + 1, (0, 255, 0) if c[j] > 0.4 else (0, 140, 255), -1, cv2.LINE_AA)
        # whole-body feet / hands (RTMW)
        if k in wb and P >= 0:
            w = wb[k]
            for jx in list(range(17, 23)) + list(range(91, 133)):
                if w[jx, 2] > 2.5:
                    cv2.circle(img, (int(w[jx, 0]), int(w[jx, 1])), max(2, th - 1), (255, 120, 255) if jx < 23 else (255, 255, 120), -1, cv2.LINE_AA)
        # coach overlays
        C = coaches.get(si) if si is not None else None
        if C is not None and P >= 0:
            o = C.overlay
            r_ = A.results[si]["frames"]
            hip = A.kp[P, k, o["hip_j"], :2]; el = A.kp[P, k, o["el_j"], :2]; wr = A.kp[P, k, o["wr_j"], :2]
            if r_["set"] - int(0.15 * A.fps) <= k <= r_["release"] + int(0.6 * A.fps) and np.isfinite(np.r_[hip, el, wr]).all():
                tol = 8 / max(C.cm, 1e-6)
                ok_al = max(abs(wr[0] - hip[0]), abs(el[0] - hip[0])) <= tol
                colA = (60, 220, 60) if ok_al else (60, 60, 255)
                top = int(min(wr[1], el[1]) - 0.1 * C.body_px)
                for yy in range(top, int(hip[1]), 18):  # dashed vertical reference through shooting hip
                    cv2.line(img, (int(hip[0]), yy), (int(hip[0]), min(int(hip[1]), yy + 10)), (255, 255, 255), max(1, th // 2), cv2.LINE_AA)
                cv2.polylines(img, [np.array([hip, el, wr]).astype(np.int32)], False, colA, th + 2, cv2.LINE_AA)
            if k <= r_["release"] and np.isfinite(A.kp[P, k, [5, 6, 15, 16], :2]).all():
                la, ra = A.kp[P, k, 15, :2], A.kp[P, k, 16, :2]
                ls, rs = A.kp[P, k, 5, :2], A.kp[P, k, 6, :2]
                yb = int(max(la[1], ra[1]) + 0.03 * C.body_px)
                cv2.line(img, (int(la[0]), yb), (int(ra[0]), yb), (255, 180, 0), th + 1, cv2.LINE_AA)
                ys = int(min(ls[1], rs[1]) - 0.03 * C.body_px)
                cv2.line(img, (int(ls[0]), ys), (int(rs[0]), ys), (255, 180, 0), th + 1, cv2.LINE_AA)
        # hoop
        hb = A.hoop_frame[k]
        if np.isfinite(hb).all():
            cv2.rectangle(img, (int(hb[0]), int(hb[1])), (int(hb[2]), int(hb[3])), (255, 200, 0), th)
        # ball
        st = A.state[k]
        bpos, bstyle = None, None
        if np.isfinite(A.ball_obs[k, 0]):
            bpos, bstyle = A.ball_obs[k, :2], "obs"
            br = A.ball_obs[k, 2]
        elif st == "hidden_hand" and A.holder[k] >= 0:
            n = A.holder[k]
            bpos = A.kp[n, k, [LWRI, RWRI], :2].mean(0); bstyle = "hand"; br = A.ball_r_med
        else:
            for sh in A.shots:
                k_last_fit = sh.get("run_fit", sh["run"])[-1]
                if sh["seg"] == A.seg_of[k] and "result" in sh and sh["result"]["frames"]["release"] <= k <= min(
                        sh["result"]["frames"]["release"] + int(2.0 * A.fps), k_last_fit + int(0.3 * A.fps)):
                    tt = A.t[k] - A.t[sh["k_first"]]
                    pr = np.array([np.polyval(sh["cx"], tt), np.polyval(sh["cy"], tt)])
                    bpos = A.from_ref(pr, k); bstyle = "pred"; br = A.ball_r_med
                    break
        if A.seg_of[k] != (A.seg_of[k - 1] if k > 0 else -1):
            trail = []
        if bpos is not None and bstyle != "pred":
            trail.append((A.to_ref(bpos, k), bstyle))
        trail = trail[-24:]
        pts = [A.from_ref(p, k).astype(int) for p, _ in trail]
        for j in range(1, len(pts)):
            cv2.line(img, tuple(pts[j - 1]), tuple(pts[j]), (0, 165, 255) if trail[j][1] == "obs" else (0, 255, 255), th, cv2.LINE_AA)
        if bpos is not None and np.all(np.isfinite(bpos)):
            colr = {"obs": (0, 128, 255), "hand": (0, 255, 255), "pred": (255, 0, 255)}[bstyle]
            cv2.circle(img, tuple(bpos.astype(int)), int(max(6, br)), colr, th, cv2.LINE_AA)
        img = cv2.resize(img, (ow, oh), interpolation=cv2.INTER_AREA)
        if strip_h:
            img = cv2.copyMakeBorder(img, 0, strip_h, 0, 0, cv2.BORDER_CONSTANT, value=(25, 25, 25))
        # text
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(pil, "RGBA")
        d.rectangle([0, 0, ow, int(oh * 0.05)], fill=(0, 0, 0, 150))
        d.text((8, 4), f"t={A.t[k]:.2f}s  f{k}", font=fsmall, fill=(255, 255, 255))
        blab = {"obs": "공: 보임", "hand": "공: 가려짐(손에 있음-추정)", "pred": "공: 가려짐/화면밖(포물선 추정)"}.get(bstyle, "공: 미검출")
        d.text((ow * 0.45, 4), blab, font=fsmall, fill=(255, 230, 120))
        if ph is not None:
            label = f"슛 {si + 1} · {PHASE_KO[ph]}"
            d.rectangle([0, int(oh * 0.05), int(ow * (0.6 if oh >= ow else 0.3)), int(oh * 0.105)], fill=(200, 30, 30, 190) if ph == "release" else (20, 20, 20, 170))
            d.text((10, int(oh * 0.055)), label, font=fbig, fill=(255, 255, 255))
            r = A.results[si]
            if ph in ("release", "flight", "result"):
                L = panel_lines(r)
                y0 = int(oh * 0.12); lh = int(oh * 0.03)
                pw = int(ow * (0.72 if oh >= ow else 0.36))
                d.rectangle([4, y0 - 4, pw, y0 + lh * len(L) + 4], fill=(0, 0, 0, 165))
                for j, line in enumerate(L):
                    d.text((10, y0 + j * lh), line, font=fsmall if j else fmid, fill=(255, 255, 255) if j else (255, 220, 0))
        C = coaches.get(si) if si is not None else None
        if C is not None:
            tl = C.timeline
            t0_, t1_ = min(tl.values()) - 0.25, tl["release"] + 0.35
            bx0, bx1 = int(ow * 0.05), int(ow * 0.95)
            by = oh + int(oh * 0.062)
            d.line([bx0, by, bx1, by], fill=(200, 200, 200), width=3)
            X = lambda tt: bx0 + (bx1 - bx0) * (tt - t0_) / (t1_ - t0_)
            names = [("ball_dip_bottom", "공최저", (255, 200, 0)), ("pocket", "포켓", (255, 255, 0)), ("leg_lowest", "하체최저", (0, 200, 255)),
                     ("leg_drive_peak", "하체최대속도", (0, 140, 255)), ("arm_ext_start", "팔신전", (255, 120, 255)), ("release", "릴리즈", (255, 60, 60))]
            rows_end = [-1e9, -1e9, -1e9]
            for key, lab, col in sorted(names, key=lambda z: tl[z[0]]):
                x_ = X(tl[key])
                d.line([x_, by - 10, x_, by + 10], fill=col, width=4)
                wl = d.textlength(lab, font=fsmall)
                lx = min(max(x_ - wl / 2, 2), ow - wl - 2)
                row = next((i for i, e in enumerate(rows_end) if lx > e + 4), int(np.argmin(rows_end)))
                rows_end[row] = lx + wl
                d.text((lx, by + 12 + row * (fsmall.size + 2)), lab, font=fsmall, fill=col)
            cx_ = X(min(max(A.t[k], t0_), t1_))
            d.polygon([(cx_ - 8, by - 22), (cx_ + 8, by - 22), (cx_, by - 8)], fill=(255, 255, 255))
            d.text((bx0, oh + 4), f"상하체 타이밍: {C.timing_cat}" + (f"  스탠스 {C.stance_ratio:.2f}×어깨" if np.isfinite(C.stance_ratio) else ""), font=fmid, fill=(255, 230, 120))
        img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        if k in key_frames:
            for i, name in key_frames[k]:
                ko = {"dip_start": "1_딥시작", "dip_bottom": "2_공최저점", "leg_lowest": "3_하체최저점", "set": "4_셋포인트", "release": "5_릴리즈", "follow": "6_팔로스루"}[name]
                fn = os.path.join(keyframe_dir, f"shot{i + 1}_{ko}.png")
                kimg = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
                dd = ImageDraw.Draw(kimg, "RGBA")
                lab_ = f"[{ko[2:]} {A.t[k]:.2f}s]"
                wl_ = dd.textlength(lab_, font=fmid)
                ky = int(oh * 0.045)
                dd.rectangle([ow - wl_ - 16, ky - 4, ow, ky + fmid.size + 6], fill=(0, 0, 0, 190))
                dd.text((ow - wl_ - 8, ky), lab_, font=fmid, fill=(255, 255, 0))
                kimg.save(fn)
                keyfiles.append(fn)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    proc.wait()
    cap.release()
    return keyfiles
