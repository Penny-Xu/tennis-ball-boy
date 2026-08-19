"""
Ball detection via the trained RF-DETR model, served locally through
Roboflow Inference's Docker container (started with `inference server
start`, listening on localhost:9001) - NOT the native in-process
InferencePipeline, which on this Jetson falls back to slow CPU-only
execution (missing a properly Jetson-matched GPU-accelerated ONNX
Runtime build). The Docker container has that correctly configured, so
routing through it via HTTP is what actually gets GPU acceleration.

This also naturally supports calling detection only when the current
state actually needs it (SCAN_FOR_BALL/CHASE_BALL/COLLECT), rather than
running continuously in the background regardless of state - a plain
synchronous call per frame, same shape as the original HSV detect_ball().

Values are pre-normalized by the Workflow (horizontal_error -1..1,
area_ratio 0..1 of frame area) - different units than the HSV detector's
pixel-based BallDetection, so this is consumed directly by a dedicated
steering function (see controller.normalized_servo_drive) rather than
forced back into pixel space.
"""
import os
from dataclasses import dataclass
from typing import Optional

from inference_sdk import InferenceHTTPClient

API_URL = "http://localhost:9001"
API_KEY = os.environ["ROBOFLOW_API_KEY"]
WORKSPACE = "penny-xu"
WORKFLOW_ID = "robot-tennis-ball-targeting-1787009571589"

_client = InferenceHTTPClient(api_url=API_URL, api_key=API_KEY)


@dataclass
class NormalizedBallTarget:
    horizontal_error: float  # -1 (far left) .. +1 (far right)
    area_ratio: float        # 0..1, grows as the robot approaches
    confidence: float


def detect_ball(frame_bgr) -> Optional[NormalizedBallTarget]:
    """Runs the Workflow on a single frame, on-demand - call this only
    when the current state actually needs a fresh detection."""
    result = _client.run_workflow(
        workspace_name=WORKSPACE,
        workflow_id=WORKFLOW_ID,
        images={"image": frame_bgr},
    )
    outputs = result[0] if isinstance(result, list) else result

    has_target = bool(outputs.get("has_target", False))
    if not has_target:
        return None

    target = outputs.get("target") or {}
    return NormalizedBallTarget(
        horizontal_error=float(target["horizontal_error"]),
        area_ratio=float(target["area_ratio"]),
        confidence=float(target["confidence"]),
    )
