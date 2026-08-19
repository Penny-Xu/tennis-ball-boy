"""
Detection-only test of the RF-DETR GPU pipeline - no Rover/motors needed,
just confirms the detector itself works and shows real round-trip timing.

Run on the Jetson (confirm `inference server status` shows it running first):
    export ROBOFLOW_API_KEY="..."
    python3 test_rf_detr_detect_only.py
"""
import sys
import time

sys.path.insert(0, ".")
from robot.camera import open_camera
from robot.rf_detr_ball_detector import detect_ball

cap = open_camera()

print("Detecting - Ctrl+C to stop.")
try:
    while True:
        loop_start = time.time()
        ok, frame = cap.read()
        if not ok:
            continue

        target = detect_ball(frame)
        elapsed = time.time() - loop_start

        if target is None:
            print(f"no ball in view  (round-trip: {elapsed:.2f}s)")
        else:
            print(f"error={target.horizontal_error:+.3f} area={target.area_ratio:.4f} "
                  f"conf={target.confidence:.2f}  (round-trip: {elapsed:.2f}s)")
except KeyboardInterrupt:
    print("stopped")
