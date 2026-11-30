#!/usr/bin/env python
"""ABC 앱용 시계열 추출: 슛마다 슈팅팔 팔꿈치 각도/무릎 각도 시계열을 series.json 으로 저장.
usage: python series.py <run_dir> [--end s]
shotform-demo 의 Analyzer 를 raw.pkl 캐시로 다시 돌려(추론 없음, 수 초) 키포인트를 얻는다.
"""
import json, os, pickle, sys, argparse
import numpy as np

SHOTFORM = os.environ.get("SHOTFORM_DIR", "/workspace/shotform-demo")
sys.path.insert(0, SHOTFORM)
from sf.core import Analyzer, angle3  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--shooter-height-cm", type=float, default=None)
    a = ap.parse_args()
    res = json.load(open(os.path.join(a.run_dir, "result.json")))
    data = pickle.load(open(os.path.join(a.run_dir, "raw.pkl"), "rb"))
    if a.end is not None:
        data["frames"] = data["frames"][:int(round((a.end - data.get("start", 0)) * data["fps"])) + 1]
    h = a.shooter_height_cm or (None if res["meta"].get("height_assumed") else res["meta"].get("height_cm"))
    A = Analyzer(data, shooter_height_cm=h, log=lambda *x, **k: None)
    A.run()
    out = {"fps": A.fps, "shots": []}
    for r in res["shots"]:
        rel = r.get("times_s", {}).get("release")
        if rel is None:
            out["shots"].append(None); continue
        # match analyzer shot by release time
        best, bd = None, 1e9
        for sh in A.shots:
            k = sh.get("k_first")
            if k is None:
                continue
            d = abs(A.t[k] - rel)
            if d < bd:
                best, bd = sh, d
        if best is None:
            out["shots"].append(None); continue
        P = best["P"]
        right = r.get("shooting_hand", "right") == "right"
        SH, EL, WR, HI, KN, AN = (6, 8, 10, 12, 14, 16) if right else (5, 7, 9, 11, 13, 15)
        t0 = r["times_s"].get("dip_start", rel) - 0.6
        t1 = rel + 1.2
        ks = [k for k in range(A.F) if t0 <= A.t[k] <= t1]
        kp = A.kp[P][ks]
        conf = kp[:, :, 2]
        elb = angle3(kp[:, SH, :2], kp[:, EL, :2], kp[:, WR, :2])
        knee = angle3(kp[:, HI, :2], kp[:, KN, :2], kp[:, AN, :2])
        ec = np.nanmin(conf[:, [SH, EL, WR]], axis=1)
        kc = np.nanmin(conf[:, [HI, KN, AN]], axis=1)
        f = lambda v: [None if not np.isfinite(x) else round(float(x), 1) for x in v]
        out["shots"].append({
            "t": [round(float(A.t[k]), 3) for k in ks],
            "elbow_deg": f(elb), "elbow_conf": f(ec * 100),
            "knee_deg": f(knee), "knee_conf": f(kc * 100),
            "match_dt": round(float(bd), 3),
        })
    json.dump(out, open(os.path.join(a.run_dir, "series.json"), "w"))
    print("series ok", len(out["shots"]))


if __name__ == "__main__":
    main()
