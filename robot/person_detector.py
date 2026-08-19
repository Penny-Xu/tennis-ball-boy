"""
Per-frame person detection, used for the "bring the ball to the nearest
person" leg. Unlike the ball or the net's white band, a person in arbitrary
clothing against a variable background doesn't have a reliable color
signature - this needs an actual (if small) object detector, which is
exactly the kind of workload the Jetson's GPU is for.

Uses a small pretrained YOLOv8n model via the `ultralytics` package,
filtered to the COCO "person" class - no custom training needed. "Closest"
is approximated by apparent bounding-box height in frame (taller = nearer),
without needing depth sensing.
"""
from dataclasses import dataclass
from typing import List

import numpy as np
from ultralytics import YOLO

PERSON_CLASS_ID = 0  # COCO class index for "person"
MIN_CONFIDENCE = 0.5

_model = None


def _get_model() -> YOLO:
    global _model
    if _model is None:
        _model = YOLO("yolov8n.pt")
    return _model


@dataclass
class PersonDetection:
    pixel_xy: tuple      # bounding-box center
    height_px: float     # bounding-box height - used as the "how close" proxy


def detect_people(frame_bgr: np.ndarray) -> List[PersonDetection]:
    model = _get_model()
    results = model(frame_bgr, classes=[PERSON_CLASS_ID], conf=MIN_CONFIDENCE, verbose=False)

    detections = []
    for box in results[0].boxes:
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        center = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
        height = y2 - y1
        detections.append(PersonDetection(pixel_xy=center, height_px=height))

    return detections


def closest(detections: List[PersonDetection]) -> PersonDetection:
    return max(detections, key=lambda d: d.height_px)
