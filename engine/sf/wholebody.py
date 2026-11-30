"""Optional pass: RTMW whole-body (133 kpts: body17 + feet6 + face68 + hands42) on the shooter's box.
Feet: 17 L_big_toe,18 L_small_toe,19 L_heel,20 R_big_toe,21 R_small_toe,22 R_heel.
Left hand 91..111, right hand 112..132 (0 wrist, 4 thumb tip, 5 index MCP, 8 index tip, 9 middle MCP, 12 middle tip...)."""
import os, pickle, time
import numpy as np
import cv2

RTMW_URL = "https://download.openmmlab.com/mmpose/v1/projects/rtmw/onnx_sdk/rtmw-dw-x-l_simcc-cocktail14_270e-384x288_20231122.zip"


def run_wholebody(video, boxes, start=0.0, cache=None, log=print):
    """boxes: dict frame_index -> xyxy (frame coords). returns dict k -> (133,3)."""
    if cache and os.path.exists(cache):
        return pickle.load(open(cache, "rb"))
    from rtmlib import RTMPose
    model = RTMPose(RTMW_URL, model_input_size=(288, 384), backend="onnxruntime", device="cpu")
    cap = cv2.VideoCapture(video)
    if start > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    out, k, t0 = {}, 0, time.time()
    last = max(boxes) if boxes else -1
    while k <= last:
        ok, frame = cap.read()
        if not ok:
            break
        if k in boxes:
            x1, y1, x2, y2 = boxes[k]
            w, h = x2 - x1, y2 - y1
            bb = [max(0, x1 - 0.1 * w), max(0, y1 - 0.08 * h), min(frame.shape[1], x2 + 0.1 * w), min(frame.shape[0], y2 + 0.05 * h)]
            kp, sc = model(frame, bboxes=[bb])
            out[k] = np.concatenate([kp[0], sc[0][:, None]], 1).astype(np.float32)
        k += 1
    cap.release()
    log(f"  [wholebody] {len(out)} frames in {time.time() - t0:.1f}s")
    if cache:
        pickle.dump(out, open(cache, "wb"))
    return out
