"""
One-off experiment: how much of the RF-DETR round-trip is the 1920x1080
frame itself (JPEG encode client-side, decode server-side, network
transfer) versus the model/GPU work confirmed in tegrastats. Not wired
into the real detector - just measuring, to decide whether downsizing is
worth doing for real in robot/rf_detr_ball_detector.py.

Run on the Jetson (server already running):
    python3 test_resize_fps.py
"""
import sys
import time

import cv2

sys.path.insert(0, ".")
from robot.camera import open_camera
from inference_sdk import InferenceHTTPClient
import os

API_URL = "http://localhost:9001"
API_KEY = os.environ["ROBOFLOW_API_KEY"]
WORKSPACE = "penny-xu"
WORKFLOW_ID = "robot-tennis-ball-targeting-1787009571589"
client = InferenceHTTPClient(api_url=API_URL, api_key=API_KEY)

WIDTHS_TO_TEST = [1920, 960, 640]

cap = open_camera()
ok, frame = cap.read()
if not ok:
    raise RuntimeError("couldn't grab a frame")

for width in WIDTHS_TO_TEST:
    scale = width / frame.shape[1]
    resized = cv2.resize(frame, (width, int(frame.shape[0] * scale))) if width != frame.shape[1] else frame

    times = []
    for _ in range(5):
        start = time.time()
        result = client.run_workflow(
            workspace_name=WORKSPACE, workflow_id=WORKFLOW_ID, images={"image": resized})
        times.append(time.time() - start)

    outputs = result[0] if isinstance(result, list) else result
    target = outputs.get("target") or {}
    avg = sum(times) / len(times)
    print(f"width={width:5d}  avg_round_trip={avg:.3f}s  "
          f"has_target={outputs.get('has_target')}  "
          f"conf={target.get('confidence')}")
