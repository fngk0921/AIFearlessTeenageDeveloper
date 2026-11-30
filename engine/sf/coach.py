"""Coach-consultation metrics (2026-11-21 자문 반영).
All thresholds below are PROVISIONAL (tune with real coach-labelled data)."""
import numpy as np
from .core import (NOSE, LEYE, REYE, LEAR, REAR, LSHO, RSHO, LELB, RELB, LWRI, RWRI, LHIP, RHIP, LKNE, RKNE, LANK, RANK,
                   nanmean_pts, interp_nan, smooth, angle3)

# ---------------- provisional, tunable constants ----------------
TIMING_TOL_MS = 100          # |offset| <= this -> '일치'
READY_ELBOW_MAX_DEG = 120    # shooting elbow at most this bent-open when legs are lowest -> arm loaded
READY_HAND_LEVEL = 0.5       # shooting wrist must be above (hip + READY_HAND_LEVEL*(shoulder-hip)) when legs are lowest
VEL_START_FRAC = 0.15        # motion "start" = first frame above this fraction of peak velocity
STANCE_NARROW, STANCE_WIDE = 0.8, 1.3     # ankle width / shoulder width
LEAN_TOL_DEG = 8             # trunk lean from vertical beyond this -> 쏠림
ALIGN_TOL_CM = 8             # wrist/elbow horizontal deviation from shooting-hip vertical line
ALIGN_TOL_DEG = 10
HIP_HINGE_MIN_DEG = 20       # hip flexion (180 - trunk/thigh angle) at dip bottom
BALL_SIDE_MIN, BALL_SIDE_MAX = 0.05, 0.6  # ball offset toward shooting side, in shoulder widths
PATH_VERTICAL_TOL_DEG = 15
LOW_RELEASE_RATIO = 1.25     # release height / body height below this = low release
LEG_DRIVE_LOW_CM = 15        # hip drop + jump below this = little leg use
FOLLOW_HOLD_MIN_MS = 300
FOLLOW_ELBOW_MIN_DEG = 145
FOREIGN_VIEW = ("back",)

CANT = "이 각도에서 판단 불가"
FOOT = {"L": (17, 18, 19), "R": (20, 21, 22)}  # big toe, small toe, heel (RTMW 133)
LH0, RH0 = 91, 112                              # hand roots in RTMW 133


def item(label, value=None, unit="", judgment="", reliability="", note="", realtime=False, extra=None):
    d = {"label": label, "value": None if value is None or (isinstance(value, float) and not np.isfinite(value)) else
         (round(float(value), 2) if isinstance(value, (int, float, np.floating, np.integer)) else value),
         "unit": unit, "judgment": judgment, "reliability": reliability, "note": note, "realtime": realtime}
    if extra:
        d.update(extra)
    return d


def cant(label, why, realtime=False):
    return item(label, None, "", CANT, "판단 불가", why, realtime)


class Coach:
    def __init__(self, A, shot_idx, wb=None):
        self.A, self.i = A, shot_idx
        self.r = A.results[shot_idx]
        self.sh = A.shots[shot_idx]
        self.P = self.sh["P"]
        # RTMW SimCC scores are not 0..1 (clearly visible body joints ~5-6) -> normalise to 0..1 by /5
        self.wb = {}
        self.stance_ratio = float('nan')
        for k_, w_ in (wb or {}).items():
            w_ = np.array(w_, np.float32).copy()
            w_[:, 2] = np.clip(w_[:, 2] / 5.0, 0, 1)
            self.wb[k_] = w_
        self.fps = A.fps
        self.ms = 1000.0 / A.fps
        f = self.r["frames"]
        self.k_st, self.k_bot, self.k_set, self.k_rel = f["dip_start"], f["dip_bottom"], f["set"], f["release"]
        a, b = A.segments[self.sh["seg"]]
        self.k0 = max(a, self.k_st - int(0.6 * self.fps))
        self.k1 = min(b, self.k_rel + int(1.6 * self.fps))
        self.body_px = self.r["scale"]["body_px"]
        self.cm = self.r["scale"]["cm_per_px"]
        self.right = self.r["shooting_hand"] == "right"
        self.view = self.r["view"]
        self.back_like = self.view == "back" or (self.view == "diagonal" and self.r["view_info"].get("face_kp_conf", 1) < 0.35)
        self.view_ko = ("뒤쪽 대각선" if self.view == "diagonal" else "뒤") if self.back_like else \
            {"side": "측면", "front": "앞", "diagonal": "앞쪽 대각선"}.get(self.view, self.view)

    # -------- basic series (frame coords) --------
    def kp(self, j, k):
        return self.A.kp[self.P, k, j, :2]

    def kc(self, j, k):
        return self.A.kconf[self.P, k, j]

    def series(self, joints, thr=0.05):
        ks = range(self.k0, self.k1)
        out = np.array([nanmean_pts(self.A.kp[self.P, k, joints, :2], self.A.kconf[self.P, k, joints], thr) for k in ks])
        return out

    def j(self, k):  # window index
        return k - self.k0

    def run(self):
        A = self.A
        S = "R" if self.right else "L"
        WR, EL, SHj, HI, KN, AN = (RWRI, RELB, RSHO, RHIP, RKNE, RANK) if self.right else (LWRI, LELB, LSHO, LHIP, LKNE, LANK)
        GWR = LWRI if self.right else RWRI
        ank = self.series([LANK, RANK]); hip = self.series([LHIP, RHIP]); sho = self.series([LSHO, RSHO])
        wr = self.series([WR], 0.02); el = self.series([EL], 0.02); hip_s = self.series([HI]); sh_s = self.series([SHj])
        ank_y = interp_nan(ank[:, 1])
        rel_hip = smooth((ank_y - hip[:, 1]) / self.body_px, 3)
        rel_wr = smooth((ank_y - wr[:, 1]) / self.body_px, 3)
        v_hip = np.gradient(rel_hip) * self.fps
        v_wr = np.gradient(rel_wr) * self.fps
        jr, jb, js, jst = self.j(self.k_rel), self.j(self.k_bot), self.j(self.k_set), self.j(self.k_st)
        n = len(rel_hip)
        res = {"view": self.view_ko, "intended_view": "앞쪽 대각선(앱 기본)", "groups": {}}
        G = res["groups"]

        # ===== 1. upper/lower timing (top priority) =====
        lo, hi_ = max(0, jst - int(0.3 * self.fps)), min(n - 1, jr + int(0.2 * self.fps))
        j_hipmin = lo + int(np.nanargmin(rel_hip[lo:jr + 1]))
        seg = v_hip[j_hipmin:min(n, jr + int(0.35 * self.fps))]
        j_legpeak = j_hipmin + int(np.nanargmax(seg)) if len(seg) else j_hipmin
        vmax_leg = np.nanmax(seg) if len(seg) else 0
        j_legstart = next((j for j in range(j_hipmin, j_legpeak + 1) if v_hip[j] > VEL_START_FRAC * vmax_leg), j_hipmin)
        segw = v_wr[jb:jr + 1]
        vmax_wr = np.nanmax(segw) if len(segw) else 0
        j_ballup = next((j for j in range(jb, jr + 1) if v_wr[j] > VEL_START_FRAC * vmax_wr), jb)
        # arm extension: shoulder->wrist distance grows toward release (projection-robust)
        armlen = np.linalg.norm(wr - sh_s, axis=1) / self.body_px
        armlen = smooth(armlen, 3)
        a0 = max(j_ballup, js - int(0.2 * self.fps))
        j_armmin = a0 + int(np.nanargmin(armlen[a0:jr + 1])) if jr >= a0 else jr
        dv = np.gradient(armlen) * self.fps
        dmax = np.nanmax(dv[j_armmin:jr + 2]) if jr + 2 > j_armmin else 0
        j_armext = next((j for j in range(j_armmin, jr + 1) if dv[j] > VEL_START_FRAC * dmax), j_armmin)
        # readiness at the lowest leg point
        elbow_ang = angle3(sh_s, el, wr)
        mid_torso_y = hip[j_hipmin, 1] + READY_HAND_LEVEL * (sho[j_hipmin, 1] - hip[j_hipmin, 1])
        hand_ok = wr[j_hipmin, 1] < mid_torso_y
        # elbow angle from behind is heavily foreshortened -> only used for non-back views
        elb_ok = True if self.back_like else bool(elbow_ang[j_hipmin] <= READY_ELBOW_MAX_DEG)
        elb_txt = "팔꿈치 각도는 뒤쪽 촬영이라 투영 왜곡으로 제외" if self.back_like else f"팔꿈치 {elbow_ang[j_hipmin]:.0f}°(≤{READY_ELBOW_MAX_DEG}°)"
        # when did the ball/hand reach the shooting pocket (above mid-torso) after the ball's dip bottom?
        mt = hip[:, 1] + READY_HAND_LEVEL * (sho[:, 1] - hip[:, 1])
        j_pocket = next((j for j in range(jb, jr + 1) if wr[j, 1] < mt[j]), jr)
        margin = (j_hipmin - j_pocket) * self.ms  # + : upper body ready before legs reach lowest point
        ready = bool(hand_ok and elb_ok and margin >= 0)
        off_ext = (j_armext - j_legpeak) * self.ms      # + : arm extends after leg drive peak
        off_drive = (j_ballup - j_legstart) * self.ms   # + : ball goes up after legs start driving
        off_rel = (jr - j_legpeak) * self.ms
        ready_j = "정상" if (ready and margin >= 67) else ("경계(겨우 맞춤)" if ready else "상체 준비가 안됨")
        if not ready:
            cat = "상체 준비가 안됨"
        elif off_ext > TIMING_TOL_MS:
            cat = "하체가 빠름"
        elif off_ext < -TIMING_TOL_MS:
            cat = "상체가 빠름"
        else:
            cat = "일치"
        wr_vis = float(np.mean([self.kc(WR, self.k0 + j) for j in range(max(0, j_hipmin - 2), min(n, j_hipmin + 3))]))
        rel_t = "추정(손목이 몸에 가려짐)" if wr_vis < 0.5 else "측정"
        tl = {"ball_dip_bottom": self.A.t[self.k0 + jb], "pocket": self.A.t[self.k0 + j_pocket], "leg_lowest": self.A.t[self.k0 + j_hipmin], "leg_drive_start": self.A.t[self.k0 + j_legstart],
              "leg_drive_peak": self.A.t[self.k0 + j_legpeak], "ball_up_start": self.A.t[self.k0 + j_ballup],
              "arm_ext_start": self.A.t[self.k0 + j_armext], "release": self.r["times_s"]["release"]}
        self.timeline = {k: round(float(v), 3) for k, v in tl.items()}
        G["1_상하체_타이밍"] = [
            item("상체 준비 여부(하체가 가장 굽혀졌을 때)", "준비됨" if ready else "준비 안됨", "",
                 ready_j, rel_t,
                 f"하체 최저점 {tl['leg_lowest']:.2f}s에 슈팅손 손목이 몸통 중간보다 {'위' if hand_ok else '아래'}; {elb_txt}", True),
            item("슛 포켓 도달 → 하체 최저점 여유", margin, "ms", "정상" if margin >= 67 else ("경계(겨우 맞춤)" if margin >= 0 else "상체 준비가 안됨"), rel_t + " ±33ms",
                 f"+면 하체 최저점 전에 공이 이미 슛 포켓(몸통 중간 위)에 도달. 공 최저 {tl['ball_dip_bottom']:.2f}s → 포켓 {tl['pocket']:.2f}s → 하체 최저 {tl['leg_lowest']:.2f}s. 정상 ≥67ms(임시값)", True),
            item("하체 신전 최대속도 → 팔 신전 시작", off_ext, "ms", cat, "측정(±%.0fms)" % self.ms,
                 f"+면 팔이 하체보다 늦게 펴짐. 허용 ±{TIMING_TOL_MS}ms(임시값)", True),
            item("하체 드라이브 시작 → 공 올리기 시작", off_drive, "ms", "참고", "측정(±%.0fms)" % self.ms, "+면 공이 다리보다 늦게 올라감"),
            item("하체 신전 최대속도 → 릴리즈", off_rel, "ms", "참고", "측정(±%.0fms)" % self.ms, ""),
            item("상하체 타이밍 종합", cat, "", cat, rel_t, "우선 '하체 굽힐 때 상체 준비'를 보고, 그다음 신전 타이밍 비교", True),
        ]
        self.timing_cat = cat

        # ===== 2. weight distribution / lean =====
        trunk = sho - hip
        lean_lat = np.degrees(np.arctan2(trunk[:, 0], -trunk[:, 1]))  # image-plane tilt (+ = toward image right)
        L2 = []
        if self.back_like or self.view == "front":
            L2.append(cant("상체 앞뒤 쏠림", f"{self.view_ko}에서 찍어 앞뒤 기울기가 깊이 방향이라 안 보임 (측면/앞쪽 대각선에서 측정)", True))
            lat = float(np.nanmean(lean_lat[jb:jr + 1]))
            sgn = 1 if self.back_like else -1
            L2.append(item("상체 좌우 기울기(딥~릴리즈 평균)", lat * sgn, "°", "정상" if abs(lat) < LEAN_TOL_DEG else ("오른쪽으로 기울어짐" if lat * sgn > 0 else "왼쪽으로 기울어짐"),
                           "측정(2D)", "+ = 슈터 기준 오른쪽", False))
        else:
            facing = np.sign(np.nanmean(self.series([NOSE])[:, 0] - hip[:, 0])) or 1
            fl = float(np.nanmean(lean_lat[jb:jr + 1])) * facing
            L2.append(item("상체 앞뒤 쏠림(딥~릴리즈 평균)", fl, "°", "정상" if abs(fl) < LEAN_TOL_DEG else ("앞으로 쏠립니다" if fl > 0 else "뒤로 쏠립니다"),
                           "측정(2D)" if self.view == "side" else "추정(투영)", "+ = 앞으로", True))
        # COM vs foot (needs feet keypoints & foot visible along its length)
        com_note, com_val = None, None
        feet = [self.wb.get(k) for k in range(self.k0 + jb - 2, self.k0 + jb + 3) if self.wb.get(k) is not None]
        if not feet:
            L2.append(cant("무게중심 발끝 비율(목표 ~60%)", "발 키포인트(전신 모델) 없음"))
        else:
            fl_len = []
            for w in feet:
                for s in ("L", "R"):
                    bt, st_, he = FOOT[s]
                    if min(w[bt, 2], w[he, 2]) > 0.3:
                        fl_len.append(np.linalg.norm(w[bt, :2] - w[he, :2]))
            exp_foot = 0.15 * self.body_px  # foot ~15% of height
            vis_ratio = (np.median(fl_len) / exp_foot) if fl_len else 0
            if vis_ratio < 0.55:
                L2.append(cant("무게중심 발끝 비율(목표 ~60%)", f"발이 카메라 쪽/반대쪽을 향해 길이가 {vis_ratio*100:.0f}%만 보임 → 발뒤꿈치-발끝 방향 위치를 2D로 못 잼 (측면/앞쪽 대각선 필요)"))
            else:
                w = feet[len(feet) // 2]
                heel = (w[19, :2] + w[22, :2]) / 2; toe = (w[17, :2] + w[20, :2]) / 2
                com = 0.55 * hip[jb] + 0.35 * sho[jb] + 0.1 * self.series([NOSE])[jb]
                ax = toe - heel
                ratio = float(np.dot(com - heel, ax) / np.dot(ax, ax))
                L2.append(item("무게중심 발끝 비율(딥 최저점)", ratio * 100, "%", "적정" if 0.5 <= ratio <= 0.7 else ("뒤꿈치 쪽" if ratio < 0.5 else "발끝 쪽 과다"),
                               "추정(2D, 몸통 질량 근사)", "목표 약 60%(코치). 0%=뒤꿈치, 100%=발끝"))
        G["2_무게중심_쏠림"] = L2

        # ===== 3. stance =====
        L3 = []
        jj = max(0, jst - 3)
        aw = np.abs(self.A.kp[self.P, self.k0 + jj, LANK, 0] - self.A.kp[self.P, self.k0 + jj, RANK, 0])
        sw = np.abs(self.A.kp[self.P, self.k0 + jj, LSHO, 0] - self.A.kp[self.P, self.k0 + jj, RSHO, 0])
        if self.view == "side":
            L3.append(cant("스탠스 너비(발목 간격/어깨너비)", "측면에서는 좌우 간격이 깊이 방향", True))
        else:
            ratio = aw / max(sw, 1)
            self.stance_ratio = float(ratio)
            jd = "적정" if STANCE_NARROW <= ratio <= STANCE_WIDE else ("스탠스가 좁습니다" if ratio < STANCE_NARROW else "스탠스가 넓습니다")
            L3.append(item("스탠스 너비(발목 간격/어깨너비)", ratio, "배", jd, "측정(2D)" if self.view in ("back", "front") else "추정(대각 투영)",
                           f"발목 간격 {aw*self.cm:.0f}cm, 어깨 {sw*self.cm:.0f}cm. 적정 {STANCE_NARROW}~{STANCE_WIDE}배(임시값)", True))
        ydiff = (self.A.kp[self.P, self.k0 + jj, LANK, 1] - self.A.kp[self.P, self.k0 + jj, RANK, 1]) * self.cm
        L3.append(item("앞뒤 발 엇갈림(주발 앞)", None, "", CANT, "판단 불가",
                       f"화면상 발목 높이차 {ydiff:+.0f}cm. 앞뒤 엇갈림은 깊이 방향이라 {self.view_ko}에선 정량 불가(11자/주발 앞 2시·8시 구분은 앞쪽 대각선 필요)"))
        if feet:
            angs = []
            w = feet[len(feet) // 2]
            for s, (bt, st_, he) in FOOT.items():
                if min(w[bt, 2], w[he, 2]) > 0.3:
                    v = w[bt, :2] - w[he, :2]
                    angs.append((s, float(np.degrees(np.arctan2(v[0], -v[1])))))
            L3.append(item("발끝 방향(화면 기준)", ", ".join(f"{'왼발' if s=='L' else '오른발'} {a:+.0f}°" for s, a in angs) or None, "",
                           "참고", "신뢰낮음", "발 방향은 바닥 평면 각도라 화면 각도와 다름. 11자/2시·8시 판정은 위에서 보거나 앞쪽 대각선+보정 필요"))
        G["3_스탠스"] = L3

        # ===== 4. alignment wrist-elbow-hip =====
        L4 = []
        for name, jx in (("셋포인트", js), ("릴리즈", min(jr, n - 1))):
            if self.view == "side":
                L4.append(cant(f"손목-팔꿈치-골반 수직 정렬({name})", "측면에서는 좌우 정렬이 깊이 방향", True))
                continue
            hx = hip_s[jx, 0]
            dw, de = (wr[jx, 0] - hx) * self.cm, (el[jx, 0] - hx) * self.cm
            vec = wr[jx] - hip_s[jx]
            ang = float(np.degrees(np.arctan2(abs(vec[0]), -vec[1])))
            worst = max(abs(dw), abs(de))
            conf = min(self.kc(WR, self.k0 + jx), self.kc(EL, self.k0 + jx), self.kc(HI, self.k0 + jx))
            L4.append(item(f"손목-팔꿈치-골반 수직 정렬({name})", worst, "cm",
                           "정렬 양호(수직선에 가까움)" if worst <= ALIGN_TOL_CM and ang <= ALIGN_TOL_DEG else "정렬 벗어남",
                           ("측정(2D)" if conf > 0.5 else "추정") + ("" if self.view in ("back", "front") else ", 대각 투영"),
                           f"골반 수직선 기준 손목 {dw:+.0f}cm, 팔꿈치 {de:+.0f}cm, 골반→손목 선 기울기 {ang:.0f}°(허용 {ALIGN_TOL_CM}cm/{ALIGN_TOL_DEG}°, 임시값)", True))
        G["4_정렬"] = L4

        # ===== 5. hip hinge =====
        if self.view == "side":
            hinge = 180 - float(angle3(sh_s[jb:jb + 1], hip_s[jb:jb + 1], self.series([KN])[jb:jb + 1])[0])
            G["5_고관절"] = [item("고관절 접힘(딥 최저점, 몸통-허벅지)", hinge, "°", "접힘 양호" if hinge >= HIP_HINGE_MIN_DEG else "고관절이 덜 접힘", "측정(2D)",
                                 f"기준 ≥{HIP_HINGE_MIN_DEG}°(임시값)")]
        else:
            G["5_고관절"] = [cant("고관절 접힘(딥 최저점, 몸통-허벅지)", f"{self.view_ko}에서는 몸통-허벅지 각도가 깊이 방향이라 안 보임(측면/앞쪽 대각선 필요). 참고: 엉덩이 하강 {self.r['metrics']['hip_drop_cm']['value']}cm")]

        # ===== 6. ball path =====
        L6 = []
        mid_x = (self.A.kp[self.P, self.k0:self.k1, LSHO, 0] + self.A.kp[self.P, self.k0:self.k1, RSHO, 0]) / 2
        shw = np.abs(self.A.kp[self.P, self.k0:self.k1, LSHO, 0] - self.A.kp[self.P, self.k0:self.k1, RSHO, 0])
        bx = self.A.ball_obs[self.k0:self.k1, 0]
        px = np.where(np.isfinite(bx), bx, wr[:, 0])
        src_ball = np.isfinite(bx[j_ballup:jr + 1]).mean() if jr >= j_ballup else 0
        if self.view == "side":
            L6.append(cant("공 위치(몸 중심선 대비 슈팅손 쪽)", "측면에서는 좌우가 깊이 방향"))
        else:
            # +: toward shooting side (shooter's right for right-hander). back view: shooter's right = image right
            sgn = (1 if self.right else -1) * (1 if self.back_like else -1)
            side = np.nanmean(((px - mid_x) / np.maximum(shw, 1))[j_ballup:jr + 1]) * sgn
            jd = "적정(슈팅손 쪽)" if BALL_SIDE_MIN <= side <= BALL_SIDE_MAX else ("가운데/반대쪽 – 슈팅손 쪽으로" if side < BALL_SIDE_MIN else "너무 바깥")
            L6.append(item("공 위치(몸 중심선 대비 슈팅손 쪽, 올리는 구간 평균)", side, "어깨너비", jd,
                           ("측정" if src_ball > 0.5 else "추정(공이 가려져 손목 위치 사용)"),
                           f"+ = 슈팅손 쪽. 적정 {BALL_SIDE_MIN}~{BALL_SIDE_MAX}(임시값). 공 관측 비율 {src_ball*100:.0f}%"))
            ys = wr[j_ballup:jr + 1, 1]; xs = px[j_ballup:jr + 1]
            if len(xs) >= 3 and np.ptp(ys) > 5:
                pa = float(np.degrees(np.arctan2(abs(xs[-1] - xs[0]), abs(ys[-1] - ys[0]))))
                L6.append(item("공 올리는 경로의 수직도(좌우 기울기)", pa, "°", "수직에 가까움" if pa <= PATH_VERTICAL_TOL_DEG else "옆으로 휘어 올라감",
                               "측정(2D)" if src_ball > 0.5 else "추정", f"좌우 이동 {abs(xs[-1]-xs[0])*self.cm:.0f}cm / 상승 {abs(ys[-1]-ys[0])*self.cm:.0f}cm. 허용 {PATH_VERTICAL_TOL_DEG}°(임시값)"))
        L6.append(cant("공과 몸 거리(몸에 붙여 올리는지)", f"몸 앞뒤 거리는 깊이 방향 → {self.view_ko}에서는 공이 몸에 가려 거리 측정 불가(측면/앞쪽 대각선 필요)") if self.view != "side"
                  else item("공과 몸 거리(올리는 구간 평균)", float(np.nanmean(np.abs(px - hip_s[:, 0])[j_ballup:jr + 1]) * self.cm), "cm", "참고", "측정(2D)", ""))
        G["6_공_경로"] = L6

        # ===== 7. release height vs leg drive =====
        m = self.r["metrics"]
        rh = m["release_height_ratio"]["value"]; hd = m["hip_drop_cm"]["value"] or 0; jh = m["jump_height_max_cm"]["value"] or 0
        drive = hd + max(0, jh)
        low = rh is not None and rh / 100 < LOW_RELEASE_RATIO
        flag = "타점이 낮은데 하체 사용이 적음" if (low and drive < LEG_DRIVE_LOW_CM) else "적정"
        G["7_타점_하체"] = [
            item("릴리즈 높이(키 대비)", rh, "%", "낮은 타점" if low else "높은 타점", m["release_height_ratio"]["status"], f"{m['release_height_cm']['value']}cm(키 {self.A.height_cm:.0f}cm{' 가정' if self.A.height_assumed else ''})"),
            item("하체 사용량(엉덩이 하강+점프)", drive, "cm", flag, "측정", f"엉덩이 하강 {hd}cm + 점프 {jh}cm. 낮은 타점(<{LOW_RELEASE_RATIO*100:.0f}%)이면 ≥{LEG_DRIVE_LOW_CM}cm 기대(임시값)")]

        # ===== 8. follow-through & wrist =====
        L8 = []
        hold = 0
        jfr = min(jr + 1, n - 1)
        head_y = self.series([NOSE, LEYE, REYE, LEAR, REAR])[:, 1]
        jend = jfr
        for j in range(jfr, n):
            if elbow_ang[j] >= FOLLOW_ELBOW_MIN_DEG and wr[j, 1] < head_y[j]:
                jend = j
            else:
                break
        hold = (jend - jfr) * self.ms
        cut = jend == n - 1
        stab = float(np.nanstd(wr[jfr:jend + 1], axis=0).mean() * self.cm) if jend > jfr else None
        L8.append(item("팔로스루 유지 시간", hold, "ms", "유지 양호" if hold >= FOLLOW_HOLD_MIN_MS else "팔로스루를 더 유지하세요",
                       "측정", f"릴리즈 후 팔꿈치 ≥{FOLLOW_ELBOW_MIN_DEG}°이고 손목이 머리 위인 시간(기준 ≥{FOLLOW_HOLD_MIN_MS}ms, 임시값)" + (" – 분석 구간 끝까지 유지(실제는 더 김)" if cut else ""), True))
        L8.append(item("팔로스루 중 손목 흔들림", stab, "cm", "참고", "측정", "유지 구간 손목 위치 표준편차"))
        hand_ok = [self.wb.get(k) for k in range(self.k_rel, min(self.k1, self.k_rel + int(0.4 * self.fps)))]
        hand_ok = [w for w in hand_ok if w is not None]
        H0 = RH0 if self.right else LH0
        hconf = float(np.mean([w[H0:H0 + 21, 2].mean() for w in hand_ok])) if hand_ok else 0
        if not hand_ok or hconf < 0.5:
            L8.append(cant("검지 방향(팔로스루 후 골대 쪽)", f"손가락 키포인트 신뢰도 낮음({hconf:.2f})" if hand_ok else "손 키포인트 없음"))
        else:
            hb = self.A.hoop_ref.get(self.sh["seg"])
            angs = []
            for k, w in zip(range(self.k_rel, self.k_rel + len(hand_ok)), hand_ok):
                v = w[H0 + 8, :2] - w[H0 + 5, :2]  # index MCP -> tip
                angs.append(np.degrees(np.arctan2(v[0], -v[1])))
            L8.append(item("검지 방향(화면상, 팔로스루 0.4s 평균)", float(np.mean(angs)), "°", "참고", "신뢰낮음",
                           f"손가락 키포인트 신뢰도 {hconf:.2f}. {self.view_ko}에서는 손가락이 골대 쪽(깊이 방향)을 향해 정확한 방향 판정 불가 – 좌우로 크게 틀어졌는지만 참고"))
        if self.back_like:
            L8.append(cant("손목 스냅(털림) 유무", "손목 꺾임은 앞뒤 방향 움직임이라 뒤에서는 손등만 보여 각도 변화가 안 보임(측면/앞쪽 대각선 + 손 키포인트 필요)"))
        elif hand_ok and hconf >= 0.5:
            w0 = self.wb.get(self.k_set); w1 = hand_ok[min(3, len(hand_ok) - 1)]
            if w0 is not None:
                f0 = float(angle3(w0[7 if not self.right else 8, :2][None], w0[H0, :2][None], w0[H0 + 9, :2][None])[0])
                f1 = float(angle3(w1[7 if not self.right else 8, :2][None], w1[H0, :2][None], w1[H0 + 9, :2][None])[0])
                L8.append(item("손목 스냅(셋→릴리즈 후 손목 각도 변화)", f1 - f0, "°", "털림 있음" if abs(f1 - f0) > 25 else "손목이 뻣뻣함(털림 부족)", "추정(2D)", ""))
        G["8_팔로스루_손목"] = L8

        # ===== 9. grip / guide hand =====
        L9 = [cant("와이드 그립 / 손바닥 접촉", "손바닥-공 접촉은 공에 가려지고 해상도도 부족(정면 근접 촬영 필요)")]
        gy = (self.A.kp[self.P, self.k_set, GWR, 1] - self.A.kp[self.P, self.k_set, WR, 1]) * self.cm
        gconf = min(self.kc(GWR, self.k_set), self.kc(WR, self.k_set))
        L9.append(item("보조손 높이(셋포인트, 슈팅손 대비)", -gy, "cm", "보조손이 약간 위" if -gy > 0 else "보조손이 슈팅손보다 아래", "추정(손목 기준)" if gconf > 0.5 else "신뢰낮음",
                       "+ = 보조손이 위. 코치 기준: 보조손은 약간 위"))
        sep = []
        for dk in (0, 2, 4):
            k = min(self.k1 - 1, self.k_rel + dk)
            sep.append(np.linalg.norm(self.A.kp[self.P, k, GWR, :2] - self.A.kp[self.P, k, WR, :2]) * self.cm)
        L9.append(item("보조손 분리(릴리즈 → +133ms 손목 간격 변화)", sep[-1] - sep[0], "cm", "분리됨" if sep[-1] - sep[0] > 5 else "보조손이 늦게 떨어짐/같이 밀어줌 가능",
                       "추정(손목 기준)", f"릴리즈 순간 손목 간격 {sep[0]:.0f}cm → {sep[-1]:.0f}cm"))
        G["9_그립_보조손"] = L9

        # ===== 10. continuity =====
        spd = np.abs(v_wr)
        pk = np.nanmax(spd[jb:jr + 1]) if jr >= jb else 1
        pause = sum(1 for j in range(js, jr) if spd[j] < 0.15 * pk) * self.ms
        G["10_연속성"] = [item("셋포인트 정지 시간(연속성)", pause, "ms", "연속적" if pause <= 67 else ("짧은 정지" if pause <= 200 else "멈춤이 길어요"), "측정(±%.0fms)" % self.ms,
                              "원/투모션 구분 대신 셋에서 멈추는 시간을 연속값으로 표시"),
                         item("셋→릴리즈 시간", m["set_to_release_ms"]["value"], "ms", "참고", m["set_to_release_ms"]["status"], "")]
        # ===== 11. not measurable =====
        G["11_측정_한계"] = [cant("공 회전(볼줄)", "포즈 모델로는 공 회전 측정 불가 – 공 표면 패턴 추적 필요"),
                         cant("캐치 손목 편안함(원핸드 패스 모양)", "캐치 순간 손목 각도는 손 키포인트+앞쪽 촬영 필요. 이 영상은 공을 처음부터 들고 있음"),
                         item("개인차 허용", None, "", "참고", "", "손바닥·손목·팔 각도의 개인차는 슛 의도와 회전이 유지되면 허용(코치)")]

        # ===== realtime list =====
        rt = [x for g in G.values() for x in g if x.get("realtime")]
        res["realtime"] = rt
        res["corrections"] = self.corrections(G)
        res["timeline_s"] = self.timeline
        res["constants"] = {k: globals()[k] for k in ("TIMING_TOL_MS", "READY_HAND_LEVEL", "READY_ELBOW_MAX_DEG", "VEL_START_FRAC", "STANCE_NARROW", "STANCE_WIDE",
                                                      "LEAN_TOL_DEG", "ALIGN_TOL_CM", "ALIGN_TOL_DEG", "HIP_HINGE_MIN_DEG", "BALL_SIDE_MIN", "BALL_SIDE_MAX",
                                                      "PATH_VERTICAL_TOL_DEG", "LOW_RELEASE_RATIO", "LEG_DRIVE_LOW_CM", "FOLLOW_HOLD_MIN_MS", "FOLLOW_ELBOW_MIN_DEG")}
        self.out = res
        # overlay helpers
        self.overlay = {"hip_j": HI, "wr_j": WR, "el_j": EL, "jr": jr}
        return res

    def corrections(self, G):
        """coach order: catch -> palm -> ball alignment/lift -> index finger -> wrist snap -> lower-body timing. max 3."""
        out = []
        find = lambda g, lab: next((x for x in G[g] if x["label"].startswith(lab)), None)
        bp = find("6_공_경로", "공 위치"); pv = find("6_공_경로", "공 올리는 경로")
        if (bp and bp["judgment"].startswith("가운데")) or (pv and pv["judgment"].startswith("옆으로")):
            out.append(("볼 정렬·올리기", "공을 몸에 붙여서 오른쪽(슈팅손 쪽)으로 수직으로 올려주세요." if self.right else "공을 몸에 붙여서 왼쪽(슈팅손 쪽)으로 수직으로 올려주세요."))
        al = [x for x in G["4_정렬"] if x["judgment"] == "정렬 벗어남"]
        if al:
            out.append(("볼 정렬(손목-팔꿈치-골반)", f"손목·팔꿈치가 슈팅쪽 골반 수직선에서 최대 {max(x['value'] for x in al):.0f}cm 벗어나 있어요. 손목·팔꿈치·골반이 한 줄이 되도록 팔꿈치를 안으로 모아 공을 올려주세요."
                        + (" (뒤쪽 대각선 2D 기준이라 앞쪽 대각선 영상으로 재확인 권장)" if self.back_like else "")))
        ix = find("8_팔로스루_손목", "검지")
        fh = find("8_팔로스루_손목", "팔로스루 유지")
        if fh and fh["judgment"].startswith("팔로스루를"):
            out.append(("팔로스루", "쏜 뒤 손목을 골대 쪽으로 잠깐 유지하세요. 검지가 골대 가운데를 가리키게요."))
        sn = find("8_팔로스루_손목", "손목 스냅")
        if sn and sn["judgment"].startswith("손목이 뻣뻣"):
            out.append(("손목 스냅", "원핸드 패스처럼 손목을 편하게 털어주세요."))
        t = self.timing_cat
        if t == "상체 준비가 안됨":
            out.append(("하체와의 타이밍", "무릎을 굽힐 때 공은 이미 슛 포켓(가슴~턱 앞, 슈팅손 쪽)에 올라와 있어야 해요. 공을 먼저 올리고 다리를 쓰세요."))
        elif t == "하체가 빠름":
            out.append(("하체와의 타이밍", "다리가 다 펴진 뒤에 팔이 나가요. 다리를 펴는 힘에 맞춰 팔을 같이 뻗어주세요."))
        elif t == "상체가 빠름":
            out.append(("하체와의 타이밍", "팔이 다리보다 먼저 나가요. 다리로 밀어 올리는 힘을 받아서 쏘세요(무게중심은 발끝 쪽 60%)."))
        return [{"rank": i + 1, "area": a, "message": msg} for i, (a, msg) in enumerate(out[:3])]
