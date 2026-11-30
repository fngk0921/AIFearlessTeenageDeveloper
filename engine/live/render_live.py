"""실시간 세션의 주석 영상(요청 시): frames.txt → session.mp4, raw.pkl 로 Analyzer 재실행 후 render.
usage: python render_live.py <run_dir>"""
import json, os, pickle, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from sf.core import Analyzer  # noqa
from sf.render import render  # noqa
from sf.coach import Coach  # noqa


def main(d):
    d = os.path.abspath(d)
    print("[render] session.mp4", flush=True)
    data = pickle.load(open(os.path.join(d, "raw.pkl"), "rb"))
    mp4 = os.path.join(d, "session.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(d, "frames.txt"),
                    "-vf", f"fps={data['fps']},format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", mp4], check=True, cwd=d)
    data["video"] = mp4
    res = json.load(open(os.path.join(d, "result.json")))
    h = None if res["meta"].get("height_assumed") else res["meta"].get("height_cm")
    print("[render] analyze", flush=True)
    A = Analyzer(data, shooter_height_cm=h, log=lambda *a, **k: None)
    results = A.run()
    coaches = {}
    for i, r in enumerate(results):
        if "error" not in r:
            try:
                c = Coach(A, i, {}); c.run(); coaches[i] = c
            except Exception as e:
                print("coach skip", i, e)
    print("[render] video", flush=True)
    tmp = tempfile.mkdtemp(prefix="kf_", dir=d)
    render(A, mp4, os.path.join(d, "annotated.tmp.mp4"), tmp, coaches=coaches, wb={})
    os.replace(os.path.join(d, "annotated.tmp.mp4"), os.path.join(d, "annotated.mp4"))
    print("[render] done", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
