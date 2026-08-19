"""
Isolated test of the RF-DETR GPU-accelerated detector (via the local
Docker inference server) + normalized steering, before wiring either into
the full robot/main.py state machine.

SAFETY: run this with the wheels raised off the ground first. Confirm sign
conventions (ball left -> negative horizontal_error -> robot turns toward
it) and that area_ratio grows as the ball approaches, before ever trusting
this with the wheels down.

Run on the Jetson (confirm `inference server status` shows it running first):
    export ROBOFLOW_API_KEY="..."
    python3 test_rf_detr_chase.py
"""
import sys
import time

sys.path.insert(0, ".")
from robot.camera import open_camera
from robot.rf_detr_ball_detector import detect_ball
from robot.controller import normalized_servo_drive
from robot.rover_serial import RoverSerial

CLOSE_ENOUGH_AREA_RATIO = 0.025  # matches the example threshold - retune once you see real values

cap = open_camera()
rover = RoverSerial()

print("Chasing - Ctrl+C to stop. WHEELS SHOULD BE RAISED FOR THIS FIRST RUN.")
try:
    while True:
        loop_start = time.time()
        ok, frame = cap.read()
        if not ok:
            continue

        target = detect_ball(frame)
        if target is None:
            rover.stop()
            print("no ball in view")
        elif target.area_ratio >= CLOSE_ENOUGH_AREA_RATIO:
            rover.stop()
            print(f"close enough: area_ratio={target.area_ratio:.4f}")
        else:
            left, right = normalized_servo_drive(
                target.horizontal_error, target.area_ratio, CLOSE_ENOUGH_AREA_RATIO)
            rover.set_speeds(left, right)
            print(f"chasing: left={left:.2f} right={right:.2f} "
                  f"error={target.horizontal_error:+.3f} area={target.area_ratio:.4f} "
                  f"conf={target.confidence:.2f}")

        print(f"  (round-trip: {time.time() - loop_start:.2f}s)")
except KeyboardInterrupt:
    pass
finally:
    rover.close()
    print("stopped")
