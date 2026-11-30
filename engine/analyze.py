#!/usr/bin/env python
"""농구 슛폼 분석 데모 (PC/서버 프로토타입).
usage: python analyze.py <video> [--rim x1,y1,x2,y2] [--shooter-height-cm 180] [--shot-distance-m 4.6] [--out DIR]
"""
import argparse, json, os, pickle, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def to_jsonable(o):
    if isinstance(o, dict):
        return {k: to_jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [to_jsonable(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return o


def main():
    ap = argparse.ArgumentParser(description="Basketball shot-form analyzer demo")
    ap.add_argument("video")
    ap.add_argument("--rim", help="림 박스(픽셀) x1,y1,x2,y2 – 골대 자동 검출이 안 될 때 / 고정 카메라")
    ap.add_argument("--shooter-height-cm", type=float, default=None, help="슈터 키(cm). 지정 안 하면 175cm 가정")
    ap.add_argument("--shot-distance-m", type=float, default=None, help="슛 거리(m). 있으면 발사각/진입각 물리 추정이 정확해짐")
    ap.add_argument("--out", default=None, help="출력 폴더 (기본: runs/<영상이름>)")
    ap.add_argument("--start", type=float, default=0.0, help="분석 시작 시각(s)")
    ap.add_argument("--end", type=float, default=None, help="분석 끝 시각(s)")
    ap.add_argument("--reuse", action="store_true", help="이전 추론 결과(raw.pkl) 재사용")
    ap.add_argument("--no-video", action="store_true", help="주석 영상 생성 생략")
    ap.add_argument("--no-coach", action="store_true", help="코치 기준(2026-11-21 자문) 분석 생략")
    ap.add_argument("--no-wholebody", action="store_true", help="RTMW 전신(발/손) 키포인트 생략")
    args = ap.parse_args()

    from sf.extract import extract, augment_colors
    from sf.core import Analyzer
    from sf.report import summary_text
    from sf.render import render

    name = os.path.splitext(os.path.basename(args.video))[0]
    out = args.out or os.path.join(HERE, "runs", name)
    os.makedirs(out, exist_ok=True)
    raw = os.path.join(out, "raw.pkl")
    t0 = time.time()
    if args.reuse and os.path.exists(raw):
        data = pickle.load(open(raw, "rb"))
        if not data.get("has_color"):
            augment_colors(data)
            pickle.dump(data, open(raw, "wb"))
        print(f"[1/3] 추론 캐시 재사용: {raw}")
    else:
        print("[1/3] 사람/공/골대 추론 중 (CPU)...")
        data = extract(args.video, raw, start=args.start, end=args.end)
    if args.end is not None:
        n_all = len(data["frames"])
        data["frames"] = data["frames"][:int(round((args.end - data.get("start", 0)) * data["fps"])) + 1]
        tot = max(data.get("nframes_total") or n_all, n_all)
        if len(data["frames"]) < tot and data.get("extract_sec"):
            data["extract_sec"] = data["extract_sec"] * len(data["frames"]) / tot  # proportional share of the cached inference time
            data["nframes_total"] = len(data["frames"])
    t1 = time.time()
    rim = [float(x) for x in args.rim.split(",")] if args.rim else None
    A = Analyzer(data, shooter_height_cm=args.shooter_height_cm, rim_box=np.array(rim) if rim else None,
                 shot_distance_m=args.shot_distance_m)
    print("[2/3] 슛 감지 및 수치 계산...")
    results = A.run()
    t2 = time.time()
    dur = A.F / A.fps
    meta = {"video": os.path.abspath(args.video), "video_name": os.path.basename(args.video), "W": A.W, "H": A.H, "fps": A.fps,
            "n_frames": A.F, "duration_s": dur, "n_segments": len(A.segments),
            "segments_s": [[round(A.t[a], 2), round(A.t[b - 1], 2)] for a, b in A.segments],
            "height_cm": A.height_cm, "height_assumed": A.height_assumed,
            "extract_sec": round(data.get("extract_sec", t1 - t0) * A.F / max(data.get("nframes_total") or A.F, A.F), 1),
            "extract_sec_per_video_sec": round(data.get("extract_sec", t1 - t0) / max((data.get("nframes_total") or A.F) / A.fps, dur, 1e-6), 2),
            "models": {"pose": "YOLO26m-pose (COCO-17) + ByteTrack", "ball_hoop": "YOLOv8 basketball/hoop (avishah3/AI-Basketball-Shot-Detection-Tracker best.pt)"}}
    coaches, coach_out, wb = {}, {}, {}
    if not args.no_coach and results:
        from sf.coach import Coach
        from sf.report import coach_text
        if not args.no_wholebody:
            try:
                from sf.wholebody import run_wholebody
                boxes = {}
                for sh, rr in zip(A.shots, results):
                    P = sh["P"]
                    f = rr.get("frames")
                    if not f:
                        continue
                    for k in range(max(0, f["dip_start"] - int(0.6 * A.fps)), min(A.F, f["release"] + int(1.6 * A.fps))):
                        if np.isfinite(A.box[P, k, 0]):
                            boxes[k] = A.box[P, k]
                print(f"[2b] 전신(발/손) 키포인트 RTMW: {len(boxes)} 프레임...")
                wb = run_wholebody(data["video"], boxes, start=data.get("start", 0), cache=os.path.join(out, "wholebody.pkl"))
            except Exception as e:
                print("  전신 모델 실패 – 발/손 항목은 판단 불가로 표시:", e)
                wb = {}
        for i, r in enumerate(results):
            if "error" in r:
                continue
            C = Coach(A, i, wb)
            coach_out[i] = C.run()
            r["coach"] = coach_out[i]
            coaches[i] = C
    txt = summary_text(meta, results, A.rejected)
    if coach_out:
        from sf.report import coach_text
        txt = "\n\n".join([coach_text(coach_out[i], i + 1) for i in sorted(coach_out)]) + "\n\n" + "=" * 60 + "\n[기본 수치]\n" + txt
    json.dump(to_jsonable({"meta": meta, "shots": results, "rejected_candidates": A.rejected}),
              open(os.path.join(out, "result.json"), "w"), ensure_ascii=False, indent=1)
    open(os.path.join(out, "summary_ko.txt"), "w").write(txt)
    keyfiles = []
    if not args.no_video:
        print("[3/3] 주석 영상/키프레임 생성...")
        keyfiles = render(A, data["video"], os.path.join(out, "annotated.mp4"), os.path.join(out, "keyframes"), coaches=coaches, wb=wb)
    t3 = time.time()
    print(txt)
    print(f"\n출력: {out}\n  result.json, summary_ko.txt" + ("" if args.no_video else ", annotated.mp4, keyframes/"))
    print(f"시간: 추론 {data.get('extract_sec', t1 - t0):.1f}s (영상 1초당 {meta['extract_sec_per_video_sec']}s), 분석 {t2 - t1:.1f}s, 렌더 {t3 - t2:.1f}s")


if __name__ == "__main__":
    main()
