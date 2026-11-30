"""Korean text summary."""
STATUS = {"measured": "측정", "inferred": "추정", "projected": "2D투영", "unreliable": "신뢰낮음", "unavailable": "측정불가"}
VIEW = {"back": "뒤", "front": "앞", "side": "측면", "diagonal": "대각선"}
ORDER = ["dip_down_ms", "dip_total_ms", "dip_depth_cm", "dip_bottom_height_rel", "bottom_to_set_ms", "set_to_release_ms",
         "total_shot_ms", "gather_to_release_ms", "hip_drop_cm", "knee_angle_min_deg", "knee_vs_ball_dip_sync_ms",
         "elbow_angle_set_deg", "elbow_angle_release_deg", "elbow_flare_deg", "set_height_rel", "release_height_cm",
         "release_height_ratio", "jump_height_max_cm", "jump_at_release_cm", "release_vs_jump_apex_ms",
         "release_angle_image_deg", "arc_apex_above_release_cm", "flight_time_to_rim_ms", "arc_apex_height_m",
         "vertical_launch_speed_mps", "release_angle_phys_deg", "entry_angle_deg", "shot_distance_m", "gravity_check_mps2"]
UNIT = {"% of height": "%(키 대비)", "deg": "°", "m/s^2": "m/s²"}


def fmt_metric(m):
    v = m["value"]
    if v is None:
        return f"- {m['label']}: 측정불가 ({m['note']})" if m.get("note") else f"- {m['label']}: 측정불가"
    u = UNIT.get(m["unit"], m["unit"])
    pm = f" ±{m['plus_minus']:.0f}" if m.get("plus_minus") and m["unit"] == "ms" else (f" ±{m['plus_minus']}" if m.get("plus_minus") else "")
    st = STATUS.get(m["status"], m["status"])
    note = f" – {m['note']}" if m.get("note") else ""
    return f"- {m['label']}: {v:g}{pm} {u}  [{st}, 신뢰도 {m['confidence']:.2f}]{note}"


def coach_hints(r):
    m = r["metrics"]
    v = lambda k: (m.get(k) or {}).get("value")
    st = lambda k: (m.get(k) or {}).get("status")
    h = []
    if v("dip_down_ms") is not None:
        if v("dip_down_ms") == 0:
            h.append("공을 내리는 딥 없이 바로 올려 쐈어요.")
        elif v("dip_down_ms") > 250:
            h.append(f"딥 하강이 {v('dip_down_ms'):.0f}ms로 긴 편이에요(빠른 슈터는 대략 100~250ms).")
    if v("set_to_release_ms") is not None and v("set_to_release_ms") > 300:
        h.append(f"셋포인트에서 릴리즈까지 {v('set_to_release_ms'):.0f}ms – 셋에서 멈추는 시간이 길어요(셋에서 정지 경향).")
    if v("total_shot_ms") is not None and v("total_shot_ms") > 900:
        h.append(f"딥 시작→릴리즈 {v('total_shot_ms'):.0f}ms로 동작이 느린 편이에요(대략 500~800ms가 흔함).")
    if v("knee_vs_ball_dip_sync_ms") is not None and abs(v("knee_vs_ball_dip_sync_ms")) > 200:
        h.append("무릎이 가장 굽혀지는 시점과 공이 가장 낮은 시점이 200ms 이상 어긋나요 – 하체/상체 리듬 분리 가능성.")
    if v("release_vs_jump_apex_ms") is not None and st("release_vs_jump_apex_ms") == "measured":
        x = v("release_vs_jump_apex_ms")
        if x > 80:
            h.append("점프 최고점을 지나 내려오면서 릴리즈했어요(힘 손실 가능).")
    if v("elbow_flare_deg") is not None and v("elbow_flare_deg") > 20 and r["view"] in ("back", "front"):
        h.append(f"셋포인트에서 팔뚝이 수직에서 {v('elbow_flare_deg'):.0f}° 기울어 팔꿈치가 바깥으로 벌어져 보여요.")
    if v("entry_angle_deg") is not None and v("entry_angle_deg") < 38:
        h.append("림 진입각이 낮아요(플랫 슛).")
    o = r.get("outcome", {})
    if o.get("result") == "miss":
        if o.get("left_right") and o.get("left_right") != "가운데" and "불가" not in o.get("left_right"):
            h.append(f"빗나간 방향: {o['left_right']} {abs(o.get('left_right_cm', 0)):.0f}cm.")
        if o.get("short_long") and "불가" not in o.get("short_long"):
            h.append(f"거리: {o['short_long']}.")
    return h


def shot_text(r):
    if "error" in r:
        return f"■ 슛 {r['shot']}: 분석 오류 – {r['error']}"
    t = r["times_s"]
    o = r["outcome"]
    res = {"make": "성공", "miss": "실패", "unknown": "판정불가"}[o.get("result", "unknown")]
    lines = [f"■ 슛 {r['shot']}  (릴리즈 {t['release']:.2f}s, 촬영 방향: {VIEW.get(r['view'], r['view'])}, 슈팅손: {'오른손' if r['shooting_hand']=='right' else '왼손'})",
             f"  결과: {res} – {o.get('detail','')}" + (f" / 좌우: {o['left_right']} {o.get('left_right_cm','')}cm" if o.get("left_right_cm") is not None else "")
             + (f" / 거리: {o['short_long']}" if o.get("short_long_cm") is not None else ""),
             f"  구간 시각: 캐치/소유 {t['gather']:.2f}s → 딥 시작 {t['dip_start']:.2f}s → 딥 최저점 {t['dip_bottom']:.2f}s → 셋 {t['set']:.2f}s → 릴리즈 {t['release']:.2f}s"]
    for k in ORDER:
        if k in r["metrics"]:
            lines.append("  " + fmt_metric(r["metrics"][k]))
    for n in r.get("notes", []):
        lines.append(f"  ※ {n}")
    hs = coach_hints(r)
    if hs:
        lines.append("  코치 코멘트(참고):")
        lines += [f"   · {x}" for x in hs]
    return "\n".join(lines)


def summary_text(meta, results, rejected):
    out = [f"농구 슛폼 분석 결과 – {meta['video_name']}",
           f"영상: {meta['W']}x{meta['H']}, {meta['fps']:.2f}fps, {meta['duration_s']:.1f}s, 장면 {meta['n_segments']}개(컷 편집 감지)",
           f"키 기준: {meta['height_cm']:.0f}cm" + (" (가정값 – --shooter-height-cm 로 지정하면 cm 수치가 정확해짐)" if meta["height_assumed"] else ""),
           f"감지된 슛 시도: {len(results)}개", ""]
    for r in results:
        out.append(shot_text(r))
        out.append("")
    if rejected:
        out.append("슛이 아니라고 판단한 동작:")
        R = {"pump_fake_or_cancelled(ball overhead, no release)": "펌프페이크/슛 취소(공이 머리 위에 있었지만 손을 떠나지 않음)",
             "rebound_or_bounce(no possession before flight)": "리바운드/바운드(손에 없던 공의 움직임)",
             "trajectory_not_toward_hoop(pass?)": "골대 방향이 아님(패스 추정)", "apex_below_head(pass?)": "공이 머리보다 안 올라감(패스 추정)",
             "ball_not_going_up(pass/drop/dribble)": "공이 위로 안 감(패스/드리블)", "not_ballistic(upward_curvature)": "포물선이 아님(손에 든 채 이동)",
             "no_shooter_near_ball_origin": "공 출발점 근처에 사람이 없음", "too_few_flight_points": "비행 관측 부족"}
        for x in rejected:
            out.append(f"  - {x['t']:.2f}s: {R.get(x['reason'], x['reason'])}")
        out.append("")
    out.append("표기: [측정]=직접 관측, [추정]=가려진 부분을 몸/공 궤적으로 추론, [2D투영]=화면상 각도(촬영 각도에 따라 실제와 다름), [신뢰낮음]=이 촬영 방향에선 참고만.")
    out.append(f"시간 수치는 프레임 단위라 ±{1000/meta['fps']:.0f}ms 오차가 있어요(60/120fps로 찍으면 더 정확).")
    return "\n".join(out)


ST_KO = {"measured": "측정", "inferred": "추정", "projected": "2D투영", "unreliable": "신뢰낮음", "unavailable": "측정불가"}
GROUP_KO = {"1_상하체_타이밍": "① 하체-상체 타이밍 (최우선)", "2_무게중심_쏠림": "② 무게중심·상체 쏠림", "3_스탠스": "③ 스탠스",
            "4_정렬": "④ 손목-팔꿈치-골반 정렬", "5_고관절": "⑤ 고관절 접힘", "6_공_경로": "⑥ 공 올리는 경로", "7_타점_하체": "⑦ 타점과 하체 사용",
            "8_팔로스루_손목": "⑧ 팔로스루·검지·손목 스냅", "9_그립_보조손": "⑨ 그립·보조손", "10_연속성": "⑩ 연속성(원/투모션 대신)",
            "11_측정_한계": "⑪ 측정 한계·개인차"}


def coach_item_line(x):
    v = x["value"]
    u = x["unit"]
    if v is None:
        vs = "-"
    elif isinstance(v, (int, float)):
        vs = f"{v:+.0f}" if u == "ms" and ("→" in x["label"]) else (f"{v:.0f}" if u in ("ms", "°") else (f"{v:.2f}" if u in ("배", "어깨너비") else f"{v:.1f}"))
    else:
        vs = str(v)
    rel = ST_KO.get(x["reliability"], x["reliability"])
    rt = " [실시간]" if x.get("realtime") else ""
    note = f" – {x['note']}" if x.get("note") else ""
    if v is None and x["judgment"] == "참고":
        return f"- {x['label']}: {x['note']}"
    if isinstance(v, str) and v == x["judgment"]:
        return f"- {x['label']}: {v}  [{rel}]{rt}{note}"
    if x["judgment"] == "이 각도에서 판단 불가":
        return f"- {x['label']}: 이 각도에서 판단 불가{rt}{note}"
    return f"- {x['label']}: {vs}{(' ' + u) if u and v is not None else ''} → {x['judgment']}  [{rel}]{rt}{note}"


def coach_text(c, shot_no):
    L = [f"■ 슛 {shot_no} 코치 기준 분석 (촬영 방향: {c['view']} / 앱 기본: {c['intended_view']})", ""]
    L.append("【우선 교정 (코치 순서: 캐치→손바닥→볼 정렬·올리기→검지·팔로스루→손목 스냅→하체 타이밍, 최대 3개)】")
    if c["corrections"]:
        for x in c["corrections"]:
            L.append(f"  {x['rank']}. [{x['area']}] {x['message']}")
    else:
        L.append("  이 각도에서 판단 가능한 항목 중 교정할 점이 뚜렷하지 않아요.")
    L.append("")
    L.append("【실시간 항목】")
    for x in c["realtime"]:
        L.append("  " + coach_item_line(x))
    L.append("")
    for g, items in c["groups"].items():
        L.append(GROUP_KO.get(g, g))
        for x in items:
            L.append("  " + coach_item_line(x))
        L.append("")
    t = c["timeline_s"]
    TK = {"ball_dip_bottom": "공 최저", "ball_up_start": "공 올리기 시작", "pocket": "슛 포켓 도달", "leg_lowest": "하체 최저", "leg_drive_start": "하체 드라이브 시작",
          "arm_ext_start": "팔 신전 시작", "leg_drive_peak": "하체 신전 최대속도", "release": "릴리즈"}
    L.append("타이밍 타임라인(클립 초): " + " → ".join(f"{TK.get(k, k)} {v:.2f}" for k, v in sorted(t.items(), key=lambda kv: kv[1])))
    L.append("※ 판정 기준값은 모두 임시값(코치 라벨 데이터로 조정 필요): " + ", ".join(f"{k}={v}" for k, v in c["constants"].items()))
    return "\n".join(L)
