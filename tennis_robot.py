import os
import time
from inference import InferencePipeline

API_KEY = os.environ["ROBOFLOW_API_KEY"]

WORKSPACE = "penny-xu"
WORKFLOW_ID = "robot-tennis-ball-targeting-1787009571589"
CAMERA_ID = 0

last_time = time.monotonic()


def send_drive_command(linear_speed: float, angular_speed: float) -> None:
    """
    Replace this with your motor-controller interface:
    serial, CAN, ROS 2 publisher, GPIO, etc.
    """
    print(
        f"drive linear={linear_speed:+.3f}, "
        f"angular={angular_speed:+.3f}"
    )


def stop_robot() -> None:
    send_drive_command(0.0, 0.0)


def on_prediction(result, video_frame):
    global last_time

    target = result.get("target") or {}
    has_target = bool(result.get("has_target", False))

    now = time.monotonic()
    dt = now - last_time
    last_time = now
    fps = 1.0 / dt if dt > 0 else 0.0

    if not has_target:
        # Replace with your scan-state behavior.
        stop_robot()
        print(f"No target | {fps:.1f} FPS")
        return

    # -1 means far left, 0 centered, +1 far right.
    horizontal_error = float(target["horizontal_error"])

    # Apparent box size; grows as the robot approaches the ball.
    area_ratio = float(target["area_ratio"])
    confidence = float(target["confidence"])

    # Example proportional steering. Verify direction signs with wheels raised.
    angular_speed = -0.8 * horizontal_error

    # Example approach policy; tune using your camera and scooper geometry.
    if area_ratio >= 0.025:
        linear_speed = 0.0
    elif abs(horizontal_error) > 0.35:
        # Rotate before driving when the ball is far off-center.
        linear_speed = 0.0
    elif area_ratio >= 0.010:
        linear_speed = 0.12
    else:
        linear_speed = 0.30

    send_drive_command(linear_speed, angular_speed)

    print(
        f"target confidence={confidence:.2f} "
        f"error={horizontal_error:+.3f} "
        f"area={area_ratio:.6f} "
        f"fps={fps:.1f}"
    )


pipeline = InferencePipeline.init_with_workflow(
    api_key=API_KEY,
    workspace_name=WORKSPACE,
    workflow_id=WORKFLOW_ID,
    video_reference=CAMERA_ID,
    max_fps=15,
    on_prediction=on_prediction,
)

try:
    pipeline.start()
    pipeline.join()
finally:
    stop_robot()
